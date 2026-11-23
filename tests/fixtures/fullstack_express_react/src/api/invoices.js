export async function fetchInvoices() {
  const res = await fetch('/api/invoices');
  return res.json();
}

export async function createInvoice(body) {
  return fetch('/api/invoices', { method: 'POST', body: JSON.stringify(body) });
}

export async function approveInvoice(id) {
  return fetch(`/api/invoices/${id}/approve`, { method: 'POST' });
}
