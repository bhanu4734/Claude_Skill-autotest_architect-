const express = require('express');
const v2Router = require('./v2');

const router = express.Router();
router.use('/v2', v2Router);

module.exports = router;
