import React, { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';

const MAX_IMAGE_SIZE = 10 * 1024 * 1024;

const CreatePost = () => {
  const [selectedFile, setSelectedFile] = useState(null);
  const [preview, setPreview] = useState('');
  const [caption, setCaption] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const fileInputRef = useRef(null);
  const navigate = useNavigate();

  useEffect(() => () => {
    if (preview) URL.revokeObjectURL(preview);
  }, [preview]);

  const selectImage = (file) => {
    if (!file) return;
    if (!file.type.startsWith('image/')) {
      setError('Choose an image file (JPEG, PNG, GIF, or WebP).');
      return;
    }
    if (file.size > MAX_IMAGE_SIZE) {
      setError('This image is larger than 10 MB. Choose a smaller file.');
      return;
    }
    setError('');
    setSelectedFile(file);
    setPreview(URL.createObjectURL(file));
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (!selectedFile) {
      setError('Choose an image before sharing your post.');
      return;
    }

    setError('');
    setLoading(true);
    try {
      const formData = new FormData();
      formData.append('image', selectedFile);
      formData.append('caption', caption.trim());
      await axios.post('/api/posts', formData);
      navigate('/');
    } catch (err) {
      setError(err.response?.data?.error || 'Your post could not be shared. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const clearImage = () => {
    setSelectedFile(null);
    setPreview('');
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  return (
    <main className="create-post-page">
      <section className="create-post-container-main" aria-labelledby="create-post-title">
        <h1 className="create-post-title" id="create-post-title">Create a post <span>Share a moment with your community</span></h1>
        <div className="create-post-content">
          <div
            className={`create-post-upload-area ${preview ? 'has-preview' : ''}`}
            onDragOver={(event) => event.preventDefault()}
            onDrop={(event) => { event.preventDefault(); selectImage(event.dataTransfer.files[0]); }}
          >
            {preview ? (
              <div className="preview-container">
                <img src={preview} alt="Selected post preview" className="preview-image" />
                <button type="button" className="change-media-btn" onClick={clearImage}>Choose another</button>
              </div>
            ) : (
              <div className="upload-placeholder">
                <span className="upload-icon" aria-hidden="true">↥</span>
                <p>Drop your photo here</p>
                <span className="upload-hint">or choose a file from your device</span>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/jpeg,image/png,image/gif,image/webp,image/*"
                  onChange={(event) => selectImage(event.target.files[0])}
                  className="file-input"
                  id="file-input"
                />
                <label htmlFor="file-input" className="select-file-btn">Choose photo</label>
                <span className="upload-hint">JPEG, PNG, GIF or WebP · up to 10 MB</span>
              </div>
            )}
          </div>
          <div className="create-post-form-section">
            <div className="creator-note"><span className="creator-avatar" aria-hidden="true">✦</span><div><strong>Your story, your way</strong><span>Add a caption to give your photo a little context.</span></div></div>
            <form onSubmit={handleSubmit} className="create-post-form">
              <label className="caption-label" htmlFor="post-caption">Caption</label>
              <textarea
                id="post-caption"
                value={caption}
                onChange={(event) => setCaption(event.target.value.slice(0, 500))}
                placeholder="What would you like to share?"
                className="caption-input"
                maxLength={500}
                rows={8}
              />
              <span className="caption-count">{caption.length}/500</span>
              {error && <div className="error-message" role="alert">{error}</div>}
              <button type="submit" className="share-button" disabled={loading || !selectedFile}>
                {loading ? 'Sharing your moment…' : 'Share post'}
              </button>
            </form>
          </div>
        </div>
      </section>
    </main>
  );
};

export default CreatePost;
