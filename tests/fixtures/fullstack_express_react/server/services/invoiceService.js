const INVOICE_STATUSES = ['DRAFT', 'SUBMITTED', 'APPROVED', 'REJECTED', 'PAID'];

function validateInvoiceTotal(total) {
  if (total <= 0) {
    throw new Error('Invoice total must be greater than zero');
  }
  return true;
}

class InvoiceService {
  async list() { return []; }
  async get(id) { return { id }; }
  async create(body) {
    validateInvoiceTotal(body.total);
    return { status: 'DRAFT', ...body };
  }
  async approve(id) {
    if (!id) {
      throw new Error('Invoice id is required');
    }
    return { id, status: 'APPROVED' };
  }
}

module.exports = new InvoiceService();
