import { Suspense, lazy, useEffect } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { CartProvider } from './context/CartContext';
import { ShippingProvider } from './context/ShippingContext';
import { WishlistProvider } from './context/WishlistContext';

import Navbar from './components/Navbar';
import Footer from './components/Footer';
import CartDrawer from './components/CartDrawer';
import CartToast from './components/CartToast';
import CustomerRoute from './components/CustomerRoute';
import SeoHead from './components/SeoHead';
import MonitoringTracker from './components/MonitoringTracker';

// Eager load primary landing & core shopping views for fast LCP
import Home from './pages/Home';
import Shop from './pages/Shop';
import ProductDetail from './pages/ProductDetail';

// Route-based code splitting for secondary and private pages
const Cart = lazy(() => import('./pages/Cart'));
const Merchandise = lazy(() => import('./pages/Merchandise'));
const MerchandiseDetail = lazy(() => import('./pages/MerchandiseDetail'));
const Collections = lazy(() => import('./pages/Collections'));
const CollectionDetail = lazy(() => import('./pages/CollectionDetail'));
const Checkout = lazy(() => import('./pages/Checkout'));
const OrderConfirmation = lazy(() => import('./pages/OrderConfirmation'));
const OrderTracking = lazy(() => import('./pages/OrderTracking'));
const MyOrders = lazy(() => import('./pages/MyOrders'));
const OrderDetails = lazy(() => import('./pages/OrderDetails'));
const PaymentHistory = lazy(() => import('./pages/PaymentHistory'));
const Login = lazy(() => import('./pages/Login'));
const Register = lazy(() => import('./pages/Register'));
const ForgotPassword = lazy(() => import('./pages/ForgotPassword'));
const ResetPassword = lazy(() => import('./pages/ResetPassword'));
const Account = lazy(() => import('./pages/Account'));
const Wishlist = lazy(() => import('./pages/Wishlist'));
const OurStory = lazy(() => import('./pages/OurStory'));
const FAQs = lazy(() => import('./pages/FAQs'));
const Contact = lazy(() => import('./pages/Contact'));
const PrivacyPolicy = lazy(() => import('./pages/PrivacyPolicy'));
const TermsConditions = lazy(() => import('./pages/TermsConditions'));
const ReturnRefundPolicy = lazy(() => import('./pages/ReturnRefundPolicy'));
const ShippingPolicy = lazy(() => import('./pages/ShippingPolicy'));
const NotFound = lazy(() => import('./pages/NotFound'));

function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  return null;
}

function RouteFallback() {
  return (
    <div className="min-h-[50vh] flex items-center justify-center bg-surface">
      <div className="w-8 h-8 border-2 border-primary border-t-transparent rounded-full animate-spin" aria-label="Loading page" />
    </div>
  );
}

/** Prevents indexing of private/account/transactional routes. */
function NoIndex({ title, children }) {
  return (
    <>
      <SeoHead title={`${title} | PeekPage`} description="Private PeekPage page." robots="noindex, nofollow" />
      {children}
    </>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <ShippingProvider>
        <WishlistProvider>
          <CartProvider>
            <Router>
            <ScrollToTop />
            <MonitoringTracker />
            <div className="flex flex-col min-h-screen w-full max-w-full overflow-x-hidden bg-surface text-on-surface antialiased selection:bg-primary selection:text-white">
              <Navbar />
              <CartDrawer />
              <CartToast />

              <main className="flex-grow w-full max-w-full pt-[104px] sm:pt-[116px]">
                <Suspense fallback={<RouteFallback />}>
                  <Routes>
                    {/* Public Indexable Routes */}
                    <Route path="/" element={<Home />} />
                    <Route path="/shop" element={<Shop />} />
                    <Route path="/product/:id" element={<ProductDetail />} />
                    <Route path="/collections" element={<Collections />} />
                    <Route path="/collections/:id" element={<CollectionDetail />} />
                    <Route path="/merchandise" element={<Merchandise />} />
                    <Route path="/merchandise/category/:slug" element={<Merchandise />} />
                    <Route path="/merchandise/:slug" element={<MerchandiseDetail />} />
                    <Route path="/privacy-policy" element={<PrivacyPolicy />} />
                    <Route path="/terms-and-conditions" element={<TermsConditions />} />
                    <Route path="/return-refund-policy" element={<ReturnRefundPolicy />} />
                    <Route path="/shipping-policy" element={<ShippingPolicy />} />
                    <Route path="/about-us" element={<OurStory />} />
                    <Route path="/about" element={<Navigate to="/about-us" replace />} />
                    <Route path="/faqs" element={<FAQs />} />
                    <Route path="/contact-us" element={<Contact />} />
                    <Route path="/contact" element={<Navigate to="/contact-us" replace />} />

                    {/* Private / Non-Indexable Routes */}
                    <Route path="/cart" element={<NoIndex title="Shopping Bag"><Cart /></NoIndex>} />
                    <Route path="/checkout" element={<NoIndex title="Checkout"><Checkout /></NoIndex>} />
                    <Route path="/order-confirmation/:id" element={<NoIndex title="Order Confirmation"><CustomerRoute><OrderConfirmation /></CustomerRoute></NoIndex>} />
                    <Route path="/order-tracking" element={<NoIndex title="Order Tracking"><OrderTracking /></NoIndex>} />
                    <Route path="/order-tracking/:id" element={<NoIndex title="Order Tracking"><OrderTracking /></NoIndex>} />
                    <Route path="/my-orders" element={<NoIndex title="My Orders"><CustomerRoute><MyOrders /></CustomerRoute></NoIndex>} />
                    <Route path="/my-orders/:id" element={<NoIndex title="Order Details"><OrderDetails /></NoIndex>} />
                    <Route path="/payment-history" element={<NoIndex title="Payment History"><CustomerRoute><PaymentHistory /></CustomerRoute></NoIndex>} />
                    <Route path="/login" element={<NoIndex title="Sign In"><Login /></NoIndex>} />
                    <Route path="/register" element={<NoIndex title="Create Account"><Register /></NoIndex>} />
                    <Route path="/forgot-password" element={<NoIndex title="Forgot Password"><ForgotPassword /></NoIndex>} />
                    <Route path="/reset-password/:uid/:token" element={<NoIndex title="Reset Password"><ResetPassword /></NoIndex>} />
                    <Route path="/account" element={<NoIndex title="My Account"><CustomerRoute><Account /></CustomerRoute></NoIndex>} />
                    <Route path="/wishlist" element={<NoIndex title="Wishlist"><Wishlist /></NoIndex>} />
                    <Route path="*" element={<NoIndex title="Page Not Found"><NotFound /></NoIndex>} />
                  </Routes>
                </Suspense>
              </main>

              <Footer />
            </div>
          </Router>
        </CartProvider>
      </WishlistProvider>
      </ShippingProvider>
    </AuthProvider>
  );
}
