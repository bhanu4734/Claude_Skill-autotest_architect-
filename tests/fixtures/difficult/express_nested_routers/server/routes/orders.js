const express = require('express');
const { authenticate } = require('../middleware/auth');

const router = express.Router();

router.get('/', (req, res) => res.json([]));
router.post('/:id/cancel', authenticate, (req, res) => res.status(200).json({ id: req.params.id }));

module.exports = router;
