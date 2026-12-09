const express = require('express');
const { db } = require('../database/db');
const { authenticateToken } = require('../middleware/auth');

const router = express.Router();

router.get('/', authenticateToken, (req, res) => {
  try {
    const userId = req.user.userId;
    const posts = db.prepare(`
      SELECT p.*, u.username, u.id as user_id,
        (SELECT COUNT(*) FROM likes WHERE post_id = p.id) AS likesCount,
        EXISTS(SELECT 1 FROM likes WHERE user_id = ? AND post_id = p.id) AS isLiked,
        (SELECT COUNT(*) FROM comments WHERE post_id = p.id) AS commentsCount
      FROM posts p
      JOIN users u ON p.user_id = u.id
      JOIN follows f ON p.user_id = f.following_id
      WHERE f.follower_id = ?
      ORDER BY p.created_at DESC
    `).all(userId, userId);

    if (posts.length === 0) return res.json({ posts: [] });

    const postIds = posts.map((post) => post.id);
    const placeholders = postIds.map(() => '?').join(',');
    const recentComments = db.prepare(`
      SELECT id, post_id, user_id, comment, created_at, username
      FROM (
        SELECT c.id, c.post_id, c.user_id, c.comment, c.created_at, u.username,
          ROW_NUMBER() OVER (PARTITION BY c.post_id ORDER BY c.created_at DESC, c.id DESC) AS position
        FROM comments c
        JOIN users u ON c.user_id = u.id
        WHERE c.post_id IN (${placeholders})
      )
      WHERE position <= 2
      ORDER BY post_id, created_at ASC, id ASC
    `).all(...postIds);

    const commentsByPost = new Map();
    recentComments.forEach((comment) => {
      const comments = commentsByPost.get(comment.post_id) || [];
      comments.push(comment);
      commentsByPost.set(comment.post_id, comments);
    });

    res.json({
      posts: posts.map((post) => ({
        ...post,
        isLiked: Boolean(post.isLiked),
        recentComments: commentsByPost.get(post.id) || []
      }))
    });
  } catch (error) {
    console.error('Get feed error:', error);
    res.status(500).json({ error: 'Internal server error' });
  }
});

module.exports = router;
