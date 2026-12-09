import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';

const API_ORIGIN = process.env.REACT_APP_API_ORIGIN || 'http://localhost:5000';

const HomeFeed = () => {
  const [posts, setPosts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [activeLikes, setActiveLikes] = useState([]);

  const fetchFeed = useCallback(async () => {
    setError('');
    setLoading(true);
    try {
      const response = await axios.get('/api/feed');
      setPosts(response.data.posts || []);
    } catch (err) {
      setError(err.response?.data?.error || 'We could not load your feed. Please try again.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchFeed();
  }, [fetchFeed]);

  const handleLike = async (postId, wasLiked) => {
    if (activeLikes.includes(postId)) return;

    setActiveLikes((current) => [...current, postId]);
    setPosts((current) => current.map((post) => (
      post.id === postId
        ? { ...post, isLiked: !wasLiked, likesCount: Math.max(0, post.likesCount + (wasLiked ? -1 : 1)) }
        : post
    )));

    try {
      await axios.post(`/api/posts/${postId}/${wasLiked ? 'unlike' : 'like'}`);
    } catch (err) {
      setPosts((current) => current.map((post) => (
        post.id === postId
          ? { ...post, isLiked: wasLiked, likesCount: Math.max(0, post.likesCount + (wasLiked ? 1 : -1)) }
          : post
      )));
    } finally {
      setActiveLikes((current) => current.filter((id) => id !== postId));
    }
  };

  const formatTime = (dateString) => {
    const date = new Date(dateString);
    if (Number.isNaN(date.getTime())) return '';
    const elapsed = Math.max(0, Date.now() - date.getTime());
    if (elapsed < 60_000) return 'Just now';
    if (elapsed < 3_600_000) return `${Math.floor(elapsed / 60_000)}m ago`;
    if (elapsed < 86_400_000) return `${Math.floor(elapsed / 3_600_000)}h ago`;
    return `${Math.floor(elapsed / 86_400_000)}d ago`;
  };

  const imageUrl = (url) => (url?.startsWith('/') ? `${API_ORIGIN}${url}` : url);

  if (loading) {
    return <div className="feed-message" role="status"><span className="loading-spinner" />Loading your feed…</div>;
  }

  if (error) {
    return (
      <div className="feed-message feed-error" role="alert">
        <h2>Something went wrong</h2>
        <p>{error}</p>
        <button type="button" className="feed-retry" onClick={fetchFeed}>Try again</button>
      </div>
    );
  }

  if (posts.length === 0) {
    return (
      <section className="feed-message feed-empty">
        <span className="empty-state-icon" aria-hidden="true">✦</span>
        <p className="eyebrow">A little quiet here</p>
        <h2>Your feed is waiting for its first moment.</h2>
        <p>Share a photo or find people to follow and the good stuff will show up here.</p>
        <Link className="feed-retry" to="/create-post">Create a post</Link>
      </section>
    );
  }

  return (
    <section className="feed-list" aria-label="Your feed">
      <header className="feed-heading">
        <div><p className="eyebrow">Your daily dose of inspiration</p><h1>Home</h1></div>
        <Link className="feed-new-post" to="/create-post" aria-label="Create a post">＋ <span>New post</span></Link>
      </header>
      {posts.map((post) => (
        <article key={post.id} className="card feed-card">
          <header className="card-header">
            <Link className="feed-author" to={`/profile/${post.user_id}`}>
              <span className="card-header-avatar" aria-hidden="true">{post.username?.charAt(0).toUpperCase() || '?'}</span>
              <span><strong>{post.username || 'Instagrammer'}</strong><small>Shared a moment</small></span>
            </Link>
            <time className="feed-post-time" dateTime={post.created_at}>{formatTime(post.created_at)}</time>
          </header>
          <Link className="feed-image-link" to={`/post/${post.id}`} aria-label={`View post by ${post.username}`}>
            <img src={imageUrl(post.image_url)} alt={post.caption || `Post by ${post.username}`} className="card-image" loading="lazy" />
          </Link>
          <div className="card-content">
            <div className="card-actions">
              <button
                type="button"
                className={`card-action-button ${post.isLiked ? 'liked' : ''}`}
                onClick={() => handleLike(post.id, post.isLiked)}
                aria-label={post.isLiked ? 'Unlike post' : 'Like post'}
                aria-pressed={Boolean(post.isLiked)}
                disabled={activeLikes.includes(post.id)}
              >
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78Z" /></svg>
              </button>
              <Link to={`/post/${post.id}`} className="card-action-button" aria-label="View comments">
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21 11.5a8.4 8.4 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.4 8.4 0 0 1-3.8-.9L3 21l1.9-5.7a8.4 8.4 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.4 8.4 0 0 1 3.8-.9h.5a8.5 8.5 0 0 1 8 8v.5Z" /></svg>
              </Link>
            </div>
            <p className="card-likes">{post.likesCount} {post.likesCount === 1 ? 'like' : 'likes'}</p>
            {post.caption && <p className="card-caption"><strong>{post.username}</strong> {post.caption}</p>}
            {post.commentsCount > 0 && (
              <div className="comments-section">
                {post.commentsCount > 2 && <Link to={`/post/${post.id}`} className="view-comments">View all {post.commentsCount} comments</Link>}
                {(post.recentComments || []).map((comment) => (
                  <p key={comment.id} className="comment"><strong>{comment.username}</strong> {comment.comment}</p>
                ))}
              </div>
            )}
            <Link to={`/post/${post.id}`} className="feed-comment-link">Add a comment…</Link>
          </div>
        </article>
      ))}
    </section>
  );
};

export default HomeFeed;
