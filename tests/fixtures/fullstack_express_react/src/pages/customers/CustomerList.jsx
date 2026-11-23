import { useEffect, useState } from 'react';
import axios from 'axios';

export default function CustomerList() {
  const [rows, setRows] = useState([]);
  useEffect(() => {
    axios.get('/api/customers').then((r) => setRows(r.data));
  }, []);
  return <ul>{rows.map((r) => <li key={r.id}>{r.name}</li>)}</ul>;
}
