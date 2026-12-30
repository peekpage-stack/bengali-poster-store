import { useCallback, useEffect, useState } from 'react';
import { Home, CheckCircle2 } from 'lucide-react';
import { adminMerchandiseApi } from '../services/merchandiseApi';
import { getApiErrorMessage } from '../services/api';

export default function HomepageManager() {
  const [posters, setPosters] = useState([]);
  const [merch, setMerch] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await adminMerchandiseApi.getHomepageConfig();
      setPosters(data.posters || []);
      setMerch(data.merchandise || []);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not load homepage configuration.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const toggleFlag = async (item, field) => {
    setError('');
    setNotice('');
    try {
      const nextVal = !item[field];
      await adminMerchandiseApi.updateHomepageItem({
        product_type: item.product_type,
        id: item.id,
        [field]: nextVal,
      });
      const updater = (list) => list.map((x) => (x.id === item.id ? { ...x, [field]: nextVal } : x));
      if (item.product_type === 'POSTER') setPosters(updater);
      else setMerch(updater);
      setNotice(`Updated "${item.title}".`);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not update homepage flag.'));
    }
  };

  const renderTable = (title, items, showOrder = false) => (
    <div className="rounded-xl border border-line bg-paper overflow-hidden">
      <div className="border-b border-line bg-sand/40 px-4 py-3 flex items-center justify-between">
        <h2 className="font-serif text-lg font-semibold text-ink">{title}</h2>
        <span className="text-xs text-muted">{items.length} items</span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-line text-muted uppercase">
            <tr>
              <th className="px-4 py-2.5">Product</th>
              <th className="px-4 py-2.5">Stock</th>
              <th className="px-4 py-2.5 text-center">Active</th>
              <th className="px-4 py-2.5 text-center">Featured</th>
              <th className="px-4 py-2.5 text-center">New Arrival</th>
              <th className="px-4 py-2.5 text-center">Best Seller</th>
              {showOrder && <th className="px-4 py-2.5 text-center">Promo</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {items.length === 0 ? (
              <tr><td colSpan={showOrder ? 7 : 6} className="px-4 py-6 text-center text-muted">No items found.</td></tr>
            ) : items.map((item) => (
              <tr key={`${item.product_type}-${item.id}`} className="hover:bg-sand/20">
                <td className="px-4 py-2.5">
                  <div className="flex items-center gap-2.5">
                    {item.image_url ? (
                      <img src={item.image_url} alt={item.title} className="h-9 w-9 rounded object-cover border border-line" />
                    ) : (
                      <div className="h-9 w-9 rounded bg-linen border border-line" />
                    )}
                    <span className="font-semibold text-ink">{item.title}</span>
                  </div>
                </td>
                <td className="px-4 py-2.5">{item.stock}</td>
                {['is_active', 'is_featured', 'is_new_arrival', 'is_best_seller', ...(showOrder ? ['is_promotional'] : [])].map((field) => (
                  <td key={field} className="px-4 py-2.5 text-center">
                    <input
                      type="checkbox"
                      checked={Boolean(item[field])}
                      onChange={() => toggleFlag(item, field)}
                      className="h-4 w-4 accent-terracotta cursor-pointer"
                    />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <div className="rounded-lg bg-terracotta-tint p-2 text-terracotta"><Home size={20} /></div>
        <div>
          <h1 className="font-serif text-3xl font-semibold text-ink">Homepage Management</h1>
          <p className="text-sm text-muted">Control which posters and merchandise appear in Featured, New Arrivals, and Best Sellers sections on the PeekPage homepage.</p>
        </div>
      </div>

      {notice && (
        <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs font-medium text-emerald-800">
          <CheckCircle2 size={14} /> {notice}
        </div>
      )}
      {error && <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">{error}</div>}

      {loading ? (
        <p className="py-10 text-center text-sm text-muted">Loading homepage items…</p>
      ) : (
        <div className="space-y-6">
          {renderTable('Posters', posters, false)}
          {renderTable('Merchandise Products', merch, true)}
        </div>
      )}
    </div>
  );
}
