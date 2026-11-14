import api from './api';

// ---------------------------------------------------------------------------
// 1. Dashboard Metrics (PostgreSQL Aggregates via Django REST API)
// ---------------------------------------------------------------------------
export const getStats = async () => {
  try {
    const res = await api.get('/orders/admin/dashboard-stats/');
    const d = res.data;

    return [
      {
        label: 'Gross revenue',
        value: `₹${Number(d.total_revenue || 0).toLocaleString('en-IN')}`,
        note: `${d.total_orders || 0} customer orders fulfilled`,
        delta: '+100%',
      },
      {
        label: 'Active orders',
        value: `${d.total_orders || 0}`,
        note: `${d.pending_orders || 0} processing · ${d.shipped_orders || 0} dispatched · ${d.delivered_orders || 0} delivered`,
      },
      {
        label: 'Low stock alerts',
        value: `${d.low_stock_count || 0}`,
        note: d.low_stock_count > 0 ? 'Requires printing restock (≤ 5 units)' : 'All inventory levels optimal',
      },
      {
        label: 'Pending fulfillment',
        value: `${d.pending_orders || 0}`,
        note: 'Awaiting packaging & courier dispatch',
      },
    ];
  } catch (error) {
    console.error('Failed to load dashboard stats:', error);
    return [];
  }
};

// ---------------------------------------------------------------------------
// 2. Poster Catalog Management (PostgreSQL CRUD)
// ---------------------------------------------------------------------------
export const getProducts = async () => {
  try {
    const res = await api.get('/products/manage/');
    return res.data.map((p) => {
      // Ensure image URL resolves to backend media if relative
      let img = p.image_url || p.image || '';
      if (img && !img.startsWith('http')) {
        img = `http://localhost:8000${img.startsWith('/') ? '' : '/'}${img}`;
      }

      return {
        id: p.id,
        title: p.title,
        bengaliTitle: p.bengali_title,
        collection: p.category,
        category: p.category,
        price: Number(p.base_price) || 0,
        stock: p.stock ?? 0,
        status: p.is_active ? 'live' : 'draft',
        image: img,
        description: p.description || '',
        sku: `PP-${String(p.title || 'POS').replace(/[^a-zA-Z]/g, '').slice(0, 3).toUpperCase()}-00${p.id}`,
      };
    });
  } catch (error) {
    console.error('Failed to load products:', error);
    return [];
  }
};

export const saveProduct = async (productData) => {
  const isUpdate = Boolean(productData.id);
  const url = isUpdate ? `/products/manage/${productData.id}/` : '/products/manage/';

  // Use FormData when an image file is attached
  if (productData.file instanceof File) {
    const fd = new FormData();
    fd.append('title', productData.title);
    fd.append('bengali_title', productData.bengaliTitle || '');
    fd.append('category', productData.collection || productData.category || 'Classic Cinema');
    fd.append('base_price', String(productData.price));
    fd.append('stock', String(productData.stock));
    fd.append('is_active', productData.status === 'live' ? 'true' : 'false');
    if (productData.description) fd.append('description', productData.description);
    fd.append('image', productData.file);

    const res = isUpdate ? await api.patch(url, fd) : await api.post(url, fd);
    return res.data;
  }

  // Fallback to standard JSON payload
  const payload = {
    title: productData.title,
    bengali_title: productData.bengaliTitle || '',
    category: productData.collection || productData.category || 'Classic Cinema',
    base_price: productData.price,
    stock: productData.stock,
    is_active: productData.status === 'live',
    description: productData.description || '',
  };

  const res = isUpdate ? await api.patch(url, payload) : await api.post(url, payload);
  return res.data;
};

export const deleteProduct = async (id) => {
  await api.delete(`/products/manage/${id}/`);
  return { id };
};

// ---------------------------------------------------------------------------
// 3. Customer Order Fulfillment (PostgreSQL + MongoDB Audit Logging)
// ---------------------------------------------------------------------------
export const getOrders = async () => {
  try {
    const res = await api.get('/orders/admin/orders/');
    return res.data.map((o) => {
      const itemsList = o.items || [];
      const totalUnits = itemsList.reduce((acc, it) => acc + (it.quantity || 1), 0);
      const details = itemsList
        .map((it) => `${it.poster_details?.title || 'Poster'} (${it.size}) × ${it.quantity}`)
        .join(', ');

      return {
        id: `#${o.id}`,
        rawId: o.id,
        customer: o.full_name,
        phone: o.phone,
        city: `${o.city} (${o.pincode})`,
        address: o.address,
        placed: new Date(o.created_at).toLocaleDateString('en-IN', {
          day: 'numeric',
          month: 'short',
          hour: '2-digit',
          minute: '2-digit',
        }),
        items: totalUnits,
        details: details || 'No item details',
        total: Number(o.total_amount) || 0,
        paymentMethod: 'Prepaid / Verified',
        status: (o.status || 'PROCESSING').toLowerCase(),
        trackingNumber: o.tracking_number,
        courierName: o.courier_name,
        deliveryNotes: o.delivery_notes,
      };
    });
  } catch (error) {
    console.error('Failed to load orders:', error);
    return [];
  }
};

export const updateOrderStatus = async (orderId, newStatus, courierData = {}) => {
  // Extract numeric primary key (handles `#1` or `1`)
  const numericId = String(orderId).replace(/\D/g, '');
  const statusMap = {
    processing: 'PROCESSING',
    packed: 'PROCESSING',
    shipped: 'SHIPPED',
    out_for_delivery: 'OUT_FOR_DELIVERY',
    delivered: 'DELIVERED',
    cancelled: 'CANCELLED',
  };

  const statusKey = String(newStatus).toLowerCase();
  const djangoStatus = statusMap[statusKey] || 'PROCESSING';

  const payload = {
    status: djangoStatus,
    ...courierData,
  };

  const res = await api.patch(`/orders/admin/orders/${numericId}/delivery/`, payload);
  return res.data;
};
