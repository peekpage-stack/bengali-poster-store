import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import App from './App.jsx';
import { AdminAuthProvider } from './context/AdminAuthContext.jsx';
import { UndoToastProvider } from './context/UndoToastContext.jsx';
import './index.css';

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter>
      <AdminAuthProvider>
        <UndoToastProvider>
          <App />
        </UndoToastProvider>
      </AdminAuthProvider>
    </BrowserRouter>
  </React.StrictMode>
);
