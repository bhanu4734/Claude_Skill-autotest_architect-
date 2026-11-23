import { useEffect, useState } from 'react';
import { fetchInvoices, approveInvoice } from '../../api/invoices';

export default function InvoiceList() {
  const [rows, setRows] = useState([]);
  useEffect(() => { fetchInvoices().then(setRows); }, []);
  return (
    <section>
      <button>Create invoice</button>
      <button>Approve</button>
      <table>{rows.map((r) => <tr key={r.id}><td>{r.number}</td></tr>)}</table>
    </section>
  );
}
