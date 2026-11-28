import { Link, Navigate, useLocation } from 'react-router-dom';

export default function OrderSuccess() {
  const { state } = useLocation();
  const order = state?.order;

  if (Number.isSafeInteger(Number(order?.id)) && Number(order.id) > 0) {
    return <Navigate to={`/order-confirmation/${Number(order.id)}`} replace />;
  }

  return (
    <section className="page-x mx-auto max-w-3xl py-16 text-center">
      <h1 className="font-headline text-3xl text-on-surface">No order confirmation is available</h1>
      <p className="mt-3 text-sm text-on-surface-variant">
        This page does not create or simulate orders. View an order from your account or continue shopping.
      </p>
      <div className="mt-6 flex justify-center gap-3">
        <Link to="/my-orders" className="rounded-xl border border-surface-container px-5 py-3 text-sm font-semibold">My Orders</Link>
        <Link to="/shop" className="rounded-xl bg-primary px-5 py-3 text-sm font-semibold text-on-primary">Continue shopping</Link>
      </div>
    </section>
  );
}
