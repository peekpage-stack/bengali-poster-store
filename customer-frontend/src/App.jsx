import { useEffect } from 'react';
import { BrowserRouter as Router, Routes, Route, useLocation } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { CartProvider } from './context/CartContext';
import { WishlistProvider } from './context/WishlistContext';

import Navbar from './components/Navbar';
import Footer from './components/Footer';
import CartDrawer from './components/CartDrawer';
import CustomerRoute from './components/CustomerRoute';

import Home from './pages/Home';
import Shop from './pages/Shop';
import ProductDetail from './pages/ProductDetail';
import Collections from './pages/Collections';
import CollectionDetail from './pages/CollectionDetail';
import Checkout from './pages/Checkout';
import OrderConfirmation from './pages/OrderConfirmation';
import OrderTracking from './pages/OrderTracking';
import MyOrders from './pages/MyOrders';
import OrderDetails from './pages/OrderDetails';
import Login from './pages/Login';
import Register from './pages/Register';
import ForgotPassword from './pages/ForgotPassword';
import ResetPassword from './pages/ResetPassword';
import Account from './pages/Account';
import Wishlist from './pages/Wishlist';
import OurStory from './pages/OurStory';
import FAQs from './pages/FAQs';
import Contact from './pages/Contact';
import GuardianVerification from './pages/GuardianVerification';
import NotFound from './pages/NotFound';

// Scroll to top on route change
function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  return null;
}

export default function App() {
  return (
    <AuthProvider>
      <WishlistProvider>
        <CartProvider>
          <Router>
            <ScrollToTop />
            <div className="flex flex-col min-h-screen w-full max-w-full overflow-x-hidden bg-surface text-on-surface antialiased selection:bg-primary selection:text-white">
              <Navbar />
              <CartDrawer />
              
              <main className="flex-grow w-full max-w-full pt-[104px] sm:pt-[116px]">
                <Routes>
                  <Route path="/" element={<Home />} />
                  <Route path="/shop" element={<Shop />} />
                  <Route path="/product/:id" element={<ProductDetail />} />
                  <Route path="/collections" element={<Collections />} />
                  <Route path="/collections/:id" element={<CollectionDetail />} />
                  <Route path="/checkout" element={<Checkout />} />
                  <Route path="/order-confirmation/:id" element={<CustomerRoute><OrderConfirmation /></CustomerRoute>} />
                  <Route path="/order-tracking" element={<OrderTracking />} />
                  <Route path="/order-tracking/:id" element={<OrderTracking />} />
                  <Route path="/my-orders" element={<CustomerRoute><MyOrders /></CustomerRoute>} />
                  <Route path="/my-orders/:id" element={<OrderDetails />} />
                  <Route path="/login" element={<Login />} />
                  <Route path="/register" element={<Register />} />
                  <Route path="/forgot-password" element={<ForgotPassword />} />
                  <Route path="/reset-password/:uid/:token" element={<ResetPassword />} />
                  <Route path="/account" element={<CustomerRoute><Account /></CustomerRoute>} />
                  <Route path="/wishlist" element={<Wishlist />} />
                  <Route path="/about" element={<OurStory />} />
                  <Route path="/faqs" element={<FAQs />} />
                  <Route path="/contact" element={<Contact />} />
                  <Route path="/guardian-verify" element={<GuardianVerification />} />
                  <Route path="/guardian-verification" element={<GuardianVerification />} />
                  <Route path="*" element={<NotFound />} />
                </Routes>
              </main>

              <Footer />
            </div>
          </Router>
        </CartProvider>
      </WishlistProvider>
    </AuthProvider>
  );
}
