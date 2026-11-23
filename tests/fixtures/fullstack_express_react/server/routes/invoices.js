const express = require('express');
const { authenticate, authorize } = require('../middleware/auth');
const invoiceService = require('../services/invoiceService');

const router = express.Router();

router.get('/', authenticate, async (req, res) => {
  res.json(await invoiceService.list());
});

router.get('/:id', authenticate, async (req, res) => {
  res.json(await invoiceService.get(req.params.id));
});

router.post('/', authenticate, authorize('accountant'), async (req, res) => {
  res.status(201).json(await invoiceService.create(req.body));
});

router.post('/:id/approve', authenticate, authorize('manager'), async (req, res) => {
  res.json(await invoiceService.approve(req.params.id));
});

router.delete('/:id', async (req, res) => {
  res.status(204).end();
});

module.exports = router;
