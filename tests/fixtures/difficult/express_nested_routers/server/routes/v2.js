const express = require('express');
const ordersRouter = require('./orders');

const router = express.Router();
router.use('/orders', ordersRouter);

module.exports = router;
