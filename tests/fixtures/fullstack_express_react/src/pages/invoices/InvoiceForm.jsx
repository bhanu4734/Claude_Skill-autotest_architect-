import { useState } from 'react';
import { createInvoice } from '../../api/invoices';

export default function InvoiceForm() {
  const [form, setForm] = useState({ number: '', total: '', notes: '' });

  async function onSubmit(e) {
    e.preventDefault();
    await createInvoice(form);
  }

  return (
    <form onSubmit={onSubmit}>
      <label htmlFor="number">Invoice number</label>
      <input id="number" name="number" type="text" required maxLength={20}
             value={form.number} onChange={(e) => setForm({ ...form, number: e.target.value })} />
      <label htmlFor="total">Total</label>
      <input id="total" name="total" type="number" required min="0.01" max="999999" />
      <label htmlFor="notes">Notes</label>
      <textarea id="notes" name="notes" maxLength={500} />
      <button type="submit">Create invoice</button>
      <button type="button">Cancel</button>
    </form>
  );
}
