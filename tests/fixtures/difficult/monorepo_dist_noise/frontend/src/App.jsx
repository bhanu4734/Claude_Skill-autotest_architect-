import { BrowserRouter, Routes, Route, Link } from 'react-router-dom';
import OrderList from './pages/orders/OrderList';
import OrderForm from './pages/orders/OrderForm';

export default function App() {
  return (
    <BrowserRouter>
      <nav><Link to="/orders">Orders</Link></nav>
      <Routes>
        <Route path="/orders" element={<OrderList />} />
        <Route path="/orders/new" element={<OrderForm />} />
      </Routes>
    </BrowserRouter>
  );
}
