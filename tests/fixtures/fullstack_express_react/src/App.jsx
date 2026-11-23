import { BrowserRouter, Routes, Route, Link } from 'react-router-dom';
import InvoiceList from './pages/invoices/InvoiceList';
import InvoiceForm from './pages/invoices/InvoiceForm';
import CustomerList from './pages/customers/CustomerList';

export default function App() {
  return (
    <BrowserRouter>
      <nav>
        <Link to="/invoices">Invoices</Link>
        <Link to="/customers">Customers</Link>
      </nav>
      <Routes>
        <Route path="/invoices" element={<InvoiceList />} />
        <Route path="/invoices/new" element={<InvoiceForm />} />
        <Route path="/customers" element={<CustomerList />} />
      </Routes>
    </BrowserRouter>
  );
}
