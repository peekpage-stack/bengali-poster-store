import { useEffect } from 'react';
import { useLocation } from 'react-router-dom';
import { trackMonitoringEvent } from '../utils/monitoring';

export default function MonitoringTracker() {
  const location = useLocation();

  useEffect(() => {
    const path = location.pathname || '/';
    let eventType = 'page_view';
    if (path.startsWith('/product/')) eventType = 'product_view';
    else if (path.startsWith('/collections/')) eventType = 'collection_view';
    else if (path === '/checkout') eventType = 'checkout_start';

    trackMonitoringEvent(eventType, '', path);
  }, [location.pathname]);

  return null;
}
