import { useEffect, useState } from 'react';

export default function OrderList() {
  const [rows, setRows] = useState([]);
  useEffect(() => {
    fetch('/api/orders').then((r) => r.json()).then(setRows);
  }, []);
  return <ul>{rows.map((r) => <li key={r.id}>{r.sku}</li>)}</ul>;
}
