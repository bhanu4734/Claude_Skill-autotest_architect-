import { BrowserRouter, Routes, Route } from 'react-router-dom';
import UserList from './pages/UserList';

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/users" element={<UserList />} />
      </Routes>
    </BrowserRouter>
  );
}
