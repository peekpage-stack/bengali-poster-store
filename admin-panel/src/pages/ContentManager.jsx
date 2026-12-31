import { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  FileText,
  Globe,
  Link2,
  Mail,
  Megaphone,
  Pencil,
  Plus,
  RefreshCw,
  Tag,
  Trash2,
} from 'lucide-react';
import DeleteConfirmationModal from '../components/DeleteConfirmationModal.jsx';
import { contentApi } from '../services/contentApi';
import { settingsApi } from '../services/settingsApi';
import { getApiErrorMessage } from '../services/api';

const SHIPPING_PLACEHOLDERS = [
  '{{DELIVERY_CHARGE}}',
  '{{FREE_SHIPPING_THRESHOLD}}',
  '{{SHIPPING_INFORMATION}}',
];

function previewPlaceholders(text, cfg) {
  if (!text || !text.includes('{{')) return text || '';
  if (!cfg) return text;
  const active = cfg.shipping_is_active !== false;
  const chargeNum = active ? Number(cfg.default_shipping_charge || 0) : 0;
  const threshNum = Number(cfg.free_shipping_threshold || 0);
  const freeOn = cfg.free_shipping_enabled !== false && threshNum > 0;
  const chargeLabel = chargeNum <= 0 ? 'FREE' : (Number.isInteger(chargeNum) ? `₹${chargeNum}` : `₹${chargeNum.toFixed(2)}`);
  const threshLabel = !active || chargeNum <= 0
    ? 'All orders'
    : (freeOn ? (Number.isInteger(threshNum) ? `₹${threshNum}` : `₹${threshNum.toFixed(2)}`) : 'Disabled');
  const info = !active
    ? 'Shipping is currently FREE across India.'
    : chargeNum <= 0
      ? 'Free shipping across India on all orders.'
      : (freeOn
        ? `Flat ${chargeLabel} shipping across India (Free on orders of ${threshLabel} or more).`
        : `Flat ${chargeLabel} shipping across India per order.`);
  return text
    .replace(/\{\{\s*DELIVERY_CHARGE\s*\}\}/g, chargeLabel)
    .replace(/\{\{\s*FREE_SHIPPING_THRESHOLD\s*\}\}/g, threshLabel)
    .replace(/\{\{\s*SHIPPING_INFORMATION\s*\}\}/g, info);
}

const SUGGESTED_KEYS = [
  ['homepage_hero_banner', 'Homepage Hero Banner'],
  ['announcement_bar', 'Announcement Bar'],
  ['about_us', 'About Us'],
  ['contact_us', 'Contact Us'],
  ['privacy_policy', 'Privacy Policy'],
  ['terms_and_conditions', 'Terms & Conditions'],
  ['shipping_policy', 'Shipping & Delivery Policy'],
  ['return_refund_policy', 'Return, Refund & Exchange Policy'],
  ['faq', 'FAQ'],
];

const PLATFORMS = ['facebook', 'instagram', 'whatsapp', 'twitter', 'youtube', 'linkedin', 'tiktok'];
const ANNOUNCEMENT_TYPES = [
  ['GENERAL', 'General Announcement'],
  ['IMPORTANT', 'Important Notice'],
  ['MAINTENANCE', 'Maintenance Notice'],
  ['PROMOTIONAL', 'Promotional Announcement'],
  ['SHIPPING', 'Shipping or Delivery Notice'],
  ['CUSTOM', 'Custom Announcement'],
];
const ANNOUNCEMENT_LOCATIONS = [
  ['TOP_BAR', 'Top Notification Bar'],
  ['HOME_SECTION', 'Homepage Announcement Section'],
  ['MAINTENANCE_BANNER', 'Prominent Maintenance Banner'],
  ['ALL_PAGES', 'All Customer Pages'],
];
const PROMO_LOCATIONS = [
  ['TOP_BAR', 'Top Announcement Bar'],
  ['HOME_BANNER', 'Homepage Promotional Banner'],
  ['PRODUCT_RIBBON', 'Product Page Promotional Ribbon'],
  ['COLLECTION_BANNER', 'Collection Page Promotional Banner'],
];
const PROMO_STYLES = [
  ['PRIMARY', 'Terracotta (Brand Primary)'],
  ['CRIMSON', 'Heritage Crimson'],
  ['GOLD', 'Atelier Gold'],
  ['CHARCOAL', 'Warm Charcoal'],
];
const toLocalInput = (iso) => (iso ? new Date(iso).toISOString().slice(0, 16) : '');
const toIsoOrNull = (val) => (val ? new Date(val).toISOString() : null);

export default function ContentManager() {
  const [activeTab, setActiveTab] = useState('blocks'); // 'blocks' | 'announcements' | 'promos' | 'snippets' | 'social' | 'inquiries'
  const [blocks, setBlocks] = useState([]);
  const [announcements, setAnnouncements] = useState([]);
  const [promoBanners, setPromoBanners] = useState([]);
  const [snippets, setSnippets] = useState([]);
  const [socialLinks, setSocialLinks] = useState([]);
  const [inquiries, setInquiries] = useState([]);
  const [shippingSettings, setShippingSettings] = useState(null);
  const [inquiryFilter, setInquiryFilter] = useState('ALL');
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState(null);

  const [blockModal, setBlockModal] = useState(null);
  const [announcementModal, setAnnouncementModal] = useState(null);
  const [promoModal, setPromoModal] = useState(null);
  const [snippetModal, setSnippetModal] = useState(null);
  const [socialModal, setSocialModal] = useState(null);
  const [saving, setSaving] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [b, s, l, inq, ann, promos, storeCfg] = await Promise.all([
        contentApi.getBlocks(),
        contentApi.getSiteSettings(),
        contentApi.getSocialLinks(),
        contentApi.getInquiries().catch(() => []),
        contentApi.getAnnouncements().catch(() => []),
        contentApi.getPromoBanners().catch(() => []),
        settingsApi.getSettings().catch(() => null),
      ]);
      setBlocks(b);
      setSnippets(s);
      setSocialLinks(l);
      setInquiries(inq);
      setAnnouncements(ann);
      setPromoBanners(promos);
      setShippingSettings(storeCfg);
    } catch (err) {
      setNotice({ type: 'error', text: getApiErrorMessage(err, 'Could not load website content.') });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleSaveBlock = async (e) => {
    e.preventDefault();
    if (!blockModal) return;
    setSaving(true);
    setNotice(null);
    try {
      const payload = {
        key: blockModal.data.key.trim().toLowerCase(),
        title_en: blockModal.data.title_en.trim(),
        title_bn: blockModal.data.title_bn.trim(),
        content_en: blockModal.data.content_en.trim(),
        content_bn: blockModal.data.content_bn.trim(),
        is_published: Boolean(blockModal.data.is_published),
        effective_date: blockModal.data.effective_date || null,
      };
      if (blockModal.mode === 'edit') {
        await contentApi.updateBlock(blockModal.data.id, payload);
        setNotice({ type: 'success', text: `Content block "${payload.key}" updated.` });
      } else {
        await contentApi.createBlock(payload);
        setNotice({ type: 'success', text: `Content block "${payload.key}" created.` });
      }
      setBlockModal(null);
      await loadAll();
    } catch (err) {
      setNotice({ type: 'error', text: getApiErrorMessage(err, 'Could not save content block.') });
    } finally {
      setSaving(false);
    }
  };

  const [deleteDialog, setDeleteDialog] = useState(null);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    const refreshAfterUndo = () => loadAll();
    window.addEventListener('admin:undo-completed', refreshAfterUndo);
    return () => window.removeEventListener('admin:undo-completed', refreshAfterUndo);
  }, [loadAll]);

  const handleDeleteBlock = (block) => {
    setDeleteDialog({
      title: 'Confirm Deletion',
      message: `Are you sure you want to delete content block "${block.key}"?`,
      onConfirm: async () => {
        setDeleting(true);
        try {
          await contentApi.deleteBlock(block.id);
          setNotice({ type: 'success', text: `Content block "${block.key}" deleted.` });
          setDeleteDialog(null);
          await loadAll();
        } catch (err) {
          setNotice({ type: 'error', text: getApiErrorMessage(err, 'Could not delete content block.') });
          setDeleteDialog(null);
        } finally {
          setDeleting(false);
        }
      },
    });
  };

  const handleSaveSnippet = async (e) => {
    e.preventDefault();
    if (!snippetModal) return;
    setSaving(true);
    setNotice(null);
    try {
      const payload = {
        name: snippetModal.data.name.trim(),
        value: snippetModal.data.value,
        description: snippetModal.data.description.trim(),
      };
      if (snippetModal.mode === 'edit') {
        await contentApi.updateSiteSetting(snippetModal.data.id, payload);
        setNotice({ type: 'success', text: `Setting "${payload.name}" updated.` });
      } else {
        await contentApi.createSiteSetting(payload);
        setNotice({ type: 'success', text: `Setting "${payload.name}" created.` });
      }
      setSnippetModal(null);
      await loadAll();
    } catch (err) {
      setNotice({ type: 'error', text: getApiErrorMessage(err, 'Could not save content setting.') });
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteSnippet = (snippet) => {
    setDeleteDialog({
      title: 'Confirm Deletion',
      message: `Are you sure you want to delete setting "${snippet.name}"?`,
      onConfirm: async () => {
        setDeleting(true);
        try {
          await contentApi.deleteSiteSetting(snippet.id);
          setNotice({ type: 'success', text: `Setting "${snippet.name}" deleted.` });
          setDeleteDialog(null);
          await loadAll();
        } catch (err) {
          setNotice({ type: 'error', text: getApiErrorMessage(err, 'Could not delete setting.') });
          setDeleteDialog(null);
        } finally {
          setDeleting(false);
        }
      },
    });
  };

  const handleSaveSocial = async (e) => {
    e.preventDefault();
    if (!socialModal) return;
    setSaving(true);
    setNotice(null);
    try {
      const payload = {
        platform: socialModal.data.platform,
        url: socialModal.data.url.trim(),
        display_order: Number(socialModal.data.display_order) || 0,
        is_active: Boolean(socialModal.data.is_active),
      };
      if (socialModal.mode === 'edit') {
        await contentApi.updateSocialLink(socialModal.data.id, payload);
        setNotice({ type: 'success', text: `Social link "${payload.platform}" updated.` });
      } else {
        await contentApi.createSocialLink(payload);
        setNotice({ type: 'success', text: `Social link "${payload.platform}" added.` });
      }
      setSocialModal(null);
      await loadAll();
    } catch (err) {
      setNotice({ type: 'error', text: getApiErrorMessage(err, 'Could not save social link.') });
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteSocial = (link) => {
    setDeleteDialog({
      title: 'Confirm Deletion',
      message: `Are you sure you want to delete the "${link.platform}" link?`,
      onConfirm: async () => {
        setDeleting(true);
        try {
          await contentApi.deleteSocialLink(link.id);
          setNotice({ type: 'success', text: `Social link "${link.platform}" removed.` });
          setDeleteDialog(null);
          await loadAll();
        } catch (err) {
          setNotice({ type: 'error', text: getApiErrorMessage(err, 'Could not remove social link.') });
          setDeleteDialog(null);
        } finally {
          setDeleting(false);
        }
      },
    });
  };

  const handleSaveAnnouncement = async (e) => {
    e.preventDefault();
    if (!announcementModal) return;
    setSaving(true);
    setNotice(null);
    try {
      const d = announcementModal.data;
      const payload = {
        title: d.title.trim(),
        content: d.content.trim(),
        announcement_type: d.announcement_type,
        display_location: d.display_location,
        is_active: Boolean(d.is_active),
        is_dismissible: Boolean(d.is_dismissible),
        priority: Number(d.priority) || 0,
        scheduled_window_text: (d.scheduled_window_text || '').trim(),
        link_url: (d.link_url || '').trim(),
        link_text: (d.link_text || '').trim(),
        start_at: toIsoOrNull(d.start_at),
        end_at: toIsoOrNull(d.end_at),
      };
      if (announcementModal.mode === 'edit') {
        await contentApi.updateAnnouncement(d.id, payload);
        setNotice({ type: 'success', text: `Announcement "${payload.title}" updated.` });
      } else {
        await contentApi.createAnnouncement(payload);
        setNotice({ type: 'success', text: `Announcement "${payload.title}" created.` });
      }
      setAnnouncementModal(null);
      await loadAll();
    } catch (err) {
      setNotice({ type: 'error', text: getApiErrorMessage(err, 'Could not save announcement.') });
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteAnnouncement = (ann) => {
    setDeleteDialog({
      title: 'Confirm Deletion',
      message: `Are you sure you want to delete announcement "${ann.title}"?`,
      onConfirm: async () => {
        setDeleting(true);
        try {
          await contentApi.deleteAnnouncement(ann.id);
          setNotice({ type: 'success', text: `Announcement "${ann.title}" deleted.` });
          setDeleteDialog(null);
          await loadAll();
        } catch (err) {
          setNotice({ type: 'error', text: getApiErrorMessage(err, 'Could not delete announcement.') });
          setDeleteDialog(null);
        } finally {
          setDeleting(false);
        }
      },
    });
  };

  const handleSavePromo = async (e) => {
    e.preventDefault();
    if (!promoModal) return;
    setSaving(true);
    setNotice(null);
    try {
      const d = promoModal.data;
      const payload = {
        title: (d.title || '').trim(),
        promo_text: d.promo_text.trim(),
        link_url: (d.link_url || '').trim(),
        link_text: (d.link_text || '').trim(),
        display_location: d.display_location,
        bg_style: d.bg_style,
        is_active: Boolean(d.is_active),
        priority: Number(d.priority) || 0,
        start_at: toIsoOrNull(d.start_at),
        end_at: toIsoOrNull(d.end_at),
        timer_enabled: Boolean(d.timer_enabled),
        expires_at: d.timer_enabled ? toIsoOrNull(d.expires_at) : null,
        hide_when_expired: Boolean(d.hide_when_expired),
      };
      if (promoModal.mode === 'edit') {
        await contentApi.updatePromoBanner(d.id, payload);
        setNotice({ type: 'success', text: 'Promotional banner updated.' });
      } else {
        await contentApi.createPromoBanner(payload);
        setNotice({ type: 'success', text: 'Promotional banner created.' });
      }
      setPromoModal(null);
      await loadAll();
    } catch (err) {
      setNotice({ type: 'error', text: getApiErrorMessage(err, 'Could not save promotional banner.') });
    } finally {
      setSaving(false);
    }
  };

  const handleDeletePromo = (promo) => {
    setDeleteDialog({
      title: 'Confirm Deletion',
      message: `Delete promotional banner "${promo.promo_text}"?`,
      onConfirm: async () => {
        setDeleting(true);
        try {
          await contentApi.deletePromoBanner(promo.id);
          setNotice({ type: 'success', text: 'Promotional banner deleted.' });
          setDeleteDialog(null);
          await loadAll();
        } catch (err) {
          setNotice({ type: 'error', text: getApiErrorMessage(err, 'Could not delete promotional banner.') });
          setDeleteDialog(null);
        } finally {
          setDeleting(false);
        }
      },
    });
  };

  const handleInquiryStatus = async (inquiry, nextStatus) => {
    setNotice(null);
    try {
      const updated = await contentApi.updateInquiryStatus(inquiry.id, nextStatus);
      setInquiries((prev) => prev.map((item) => (item.id === inquiry.id ? updated : item)));
      setNotice({ type: 'success', text: `Enquiry #${inquiry.id} marked as ${nextStatus.replace('_', ' ')}.` });
    } catch (err) {
      setNotice({ type: 'error', text: getApiErrorMessage(err, 'Could not update enquiry status.') });
    }
  };

  const filteredInquiries = inquiryFilter === 'ALL'
    ? inquiries
    : inquiries.filter((i) => i.status === inquiryFilter);

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-serif text-3xl md:text-4xl text-ink">Website Content Management</h1>
          <p className="mt-1 text-sm text-muted">
            Manage homepage banners, static policy pages, announcements, and footer social links (no SEO tools).
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button type="button" onClick={loadAll} disabled={loading} className="btn btn-outline btn-sm">
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} /> Refresh
          </button>
          {activeTab === 'blocks' && (
            <button
              type="button"
              onClick={() =>
                setBlockModal({
                  mode: 'create',
                  data: {
                    key: '',
                    title_en: '',
                    title_bn: '',
                    content_en: '',
                    content_bn: '',
                    is_published: false,
                    effective_date: new Date().toISOString().slice(0, 10),
                  },
                })
              }
              className="btn btn-primary btn-sm"
            >
              <Plus size={14} /> New Content Block
            </button>
          )}
          {activeTab === 'announcements' && (
            <button
              type="button"
              onClick={() =>
                setAnnouncementModal({
                  mode: 'create',
                  data: {
                    title: '',
                    content: '',
                    announcement_type: 'GENERAL',
                    display_location: 'TOP_BAR',
                    is_active: true,
                    is_dismissible: true,
                    priority: 0,
                    scheduled_window_text: '',
                    link_url: '',
                    link_text: '',
                    start_at: '',
                    end_at: '',
                  },
                })
              }
              className="btn btn-primary btn-sm"
            >
              <Plus size={14} /> New Announcement
            </button>
          )}
          {activeTab === 'promos' && (
            <button
              type="button"
              onClick={() =>
                setPromoModal({
                  mode: 'create',
                  data: {
                    title: '',
                    promo_text: '',
                    link_url: '',
                    link_text: 'Shop Now',
                    display_location: 'TOP_BAR',
                    bg_style: 'PRIMARY',
                    is_active: true,
                    priority: 0,
                    start_at: '',
                    end_at: '',
                    timer_enabled: false,
                    expires_at: '',
                    hide_when_expired: true,
                  },
                })
              }
              className="btn btn-primary btn-sm"
            >
              <Plus size={14} /> New Offer Banner
            </button>
          )}
          {activeTab === 'snippets' && (
            <button
              type="button"
              onClick={() =>
                setSnippetModal({
                  mode: 'create',
                  data: { name: '', value: '', description: '' },
                })
              }
              className="btn btn-primary btn-sm"
            >
              <Plus size={14} /> New Announcement / Snippet
            </button>
          )}
          {activeTab === 'social' && (
            <button
              type="button"
              onClick={() =>
                setSocialModal({
                  mode: 'create',
                  data: { platform: 'instagram', url: 'https://', display_order: 0, is_active: true },
                })
              }
              className="btn btn-primary btn-sm"
            >
              <Plus size={14} /> Add Social Link
            </button>
          )}
        </div>
      </div>

      {notice && (
        <div
          className={`flex items-center gap-2 rounded-xl border p-4 text-sm ${
            notice.type === 'error'
              ? 'border-red-200 bg-red-50 text-red-800'
              : 'border-emerald-200 bg-emerald-50 text-emerald-800'
          }`}
          role={notice.type === 'error' ? 'alert' : 'status'}
        >
          {notice.type === 'error' ? <AlertCircle size={17} /> : <CheckCircle2 size={17} />}
          <span>{notice.text}</span>
        </div>
      )}

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-line pb-3">
        <button
          type="button"
          onClick={() => setActiveTab('blocks')}
          className={`chip ${activeTab === 'blocks' ? 'chip-active' : ''}`}
        >
          <FileText size={13} className="mr-1.5" /> Banners & Static Pages ({blocks.length})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('announcements')}
          className={`chip ${activeTab === 'announcements' ? 'chip-active' : ''}`}
        >
          <Megaphone size={13} className="mr-1.5" /> Live Announcements ({announcements.length})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('promos')}
          className={`chip ${activeTab === 'promos' ? 'chip-active' : ''}`}
        >
          <Tag size={13} className="mr-1.5" /> Offer Banners ({promoBanners.length})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('snippets')}
          className={`chip ${activeTab === 'snippets' ? 'chip-active' : ''}`}
        >
          <Globe size={13} className="mr-1.5" /> Announcements & Snippets ({snippets.length})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('social')}
          className={`chip ${activeTab === 'social' ? 'chip-active' : ''}`}
        >
          <Link2 size={13} className="mr-1.5" /> Social Links ({socialLinks.length})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('inquiries')}
          className={`chip ${activeTab === 'inquiries' ? 'chip-active' : ''}`}
        >
          <Mail size={13} className="mr-1.5" /> Contact Enquiries ({inquiries.length})
        </button>
      </div>

      {/* Tab 1: Blocks */}
      {activeTab === 'blocks' && (
        <div className="card overflow-hidden shadow-xs">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-line bg-paper font-semibold text-muted">
              <tr>
                <th className="px-4 py-3">Key</th>
                <th className="px-4 py-3">Title (EN / BN)</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Effective Date</th>
                <th className="px-4 py-3">Updated</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line/60">
              {loading ? (
                <tr>
                  <td colSpan={6} className="px-4 py-12 text-center text-muted">Loading content blocks…</td>
                </tr>
              ) : blocks.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-12 text-center text-muted">
                    No content blocks yet. Create a banner or static page block to get started.
                  </td>
                </tr>
              ) : (
                blocks.map((block) => (
                  <tr key={block.id} className="hover:bg-sand/25">
                    <td className="px-4 py-3 font-mono font-semibold text-ink">{block.key}</td>
                    <td className="px-4 py-3">
                      <p className="font-semibold text-ink">{block.title_en}</p>
                      {block.title_bn && <p className="font-bangla text-terracotta">{block.title_bn}</p>}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                          block.is_published !== false
                            ? 'bg-emerald-100 text-emerald-800'
                            : 'bg-amber-100 text-amber-800'
                        }`}
                      >
                        {block.is_published !== false ? 'Published' : 'Draft'}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-muted whitespace-nowrap">
                      {block.effective_date || '—'}
                    </td>
                    <td className="px-4 py-3 text-muted whitespace-nowrap">
                      {block.updated_at ? new Date(block.updated_at).toLocaleDateString('en-IN') : '—'}
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() =>
                            setBlockModal({
                              mode: 'edit',
                              data: {
                                ...block,
                                is_published: block.is_published !== false,
                                effective_date: block.effective_date || '',
                              },
                            })
                          }
                          className="rounded p-1.5 text-muted hover:bg-sand hover:text-ink"
                          aria-label={`Edit ${block.key}`}
                        >
                          <Pencil size={15} />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteBlock(block)}
                          className="rounded p-1.5 text-danger hover:bg-red-50"
                          aria-label={`Delete ${block.key}`}
                        >
                          <Trash2 size={15} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}

      {/* Tab: Live Announcements & Maintenance Notices */}
      {activeTab === 'announcements' && (
        <div className="card overflow-hidden shadow-xs">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-line bg-paper font-semibold text-muted">
              <tr>
                <th className="px-4 py-3">Title / Content</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Location</th>
                <th className="px-4 py-3 text-center">Priority</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line/60">
              {announcements.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-12 text-center text-muted">
                    No structured announcements yet. Create a General or Maintenance Notice to display it live on the storefront.
                  </td>
                </tr>
              ) : (
                announcements.map((ann) => (
                  <tr key={ann.id} className="hover:bg-sand/25">
                    <td className="px-4 py-3 max-w-sm">
                      <p className="font-semibold text-ink">{ann.title}</p>
                      <p className="text-muted truncate">{ann.content}</p>
                    </td>
                    <td className="px-4 py-3">
                      <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${ann.announcement_type === 'MAINTENANCE' ? 'bg-amber-100 text-amber-900' : 'bg-linen text-ink border border-line'}`}>
                        {ann.type_display || ann.announcement_type}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-muted">{ann.location_display || ann.display_location}</td>
                    <td className="px-4 py-3 text-center font-mono">{ann.priority}</td>
                    <td className="px-4 py-3">
                      <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${ann.is_active ? 'bg-emerald-100 text-emerald-800' : 'bg-sand text-muted'}`}>
                        {ann.is_active ? 'Active' : 'Inactive'}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() =>
                            setAnnouncementModal({
                              mode: 'edit',
                              data: {
                                ...ann,
                                start_at: toLocalInput(ann.start_at),
                                end_at: toLocalInput(ann.end_at),
                              },
                            })
                          }
                          className="rounded p-1.5 text-muted hover:bg-sand hover:text-ink"
                        >
                          <Pencil size={15} />
                        </button>
                        <button type="button" onClick={() => handleDeleteAnnouncement(ann)} className="rounded p-1.5 text-danger hover:bg-red-50">
                          <Trash2 size={15} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}

      {/* Tab: Promotional Banners & Offer Ribbons */}
      {activeTab === 'promos' && (
        <div className="card overflow-hidden shadow-xs">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-line bg-paper font-semibold text-muted">
              <tr>
                <th className="px-4 py-3">Offer Text</th>
                <th className="px-4 py-3">Location</th>
                <th className="px-4 py-3">Countdown</th>
                <th className="px-4 py-3 text-center">Priority</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line/60">
              {promoBanners.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-12 text-center text-muted">
                    No promotional banners yet. Create an offer ribbon with an optional countdown timer.
                  </td>
                </tr>
              ) : (
                promoBanners.map((promo) => (
                  <tr key={promo.id} className="hover:bg-sand/25">
                    <td className="px-4 py-3 max-w-sm">
                      <p className="font-semibold text-ink">{promo.promo_text}</p>
                      {promo.link_url && <p className="text-[11px] text-terracotta truncate">{promo.link_url}</p>}
                    </td>
                    <td className="px-4 py-3 text-muted">{promo.location_display || promo.display_location}</td>
                    <td className="px-4 py-3">
                      {promo.timer_enabled && promo.expires_at ? (
                        <span className={`text-[11px] font-semibold ${promo.is_expired ? 'text-danger' : 'text-ink'}`}>
                          {promo.is_expired ? 'Expired' : new Date(promo.expires_at).toLocaleString('en-IN')}
                        </span>
                      ) : (
                        <span className="text-muted">No timer</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-center font-mono">{promo.priority}</td>
                    <td className="px-4 py-3">
                      <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${promo.is_active && !promo.is_expired ? 'bg-emerald-100 text-emerald-800' : 'bg-sand text-muted'}`}>
                        {promo.is_expired ? 'Expired' : promo.is_active ? 'Active' : 'Inactive'}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() =>
                            setPromoModal({
                              mode: 'edit',
                              data: {
                                ...promo,
                                start_at: toLocalInput(promo.start_at),
                                end_at: toLocalInput(promo.end_at),
                                expires_at: toLocalInput(promo.expires_at),
                              },
                            })
                          }
                          className="rounded p-1.5 text-muted hover:bg-sand hover:text-ink"
                        >
                          <Pencil size={15} />
                        </button>
                        <button type="button" onClick={() => handleDeletePromo(promo)} className="rounded p-1.5 text-danger hover:bg-red-50">
                          <Trash2 size={15} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}

      {/* Tab 2: Snippets */}
      {activeTab === 'snippets' && (
        <div className="card overflow-hidden shadow-xs">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-line bg-paper font-semibold text-muted">
              <tr>
                <th className="px-4 py-3">Name</th>
                <th className="px-4 py-3">Value</th>
                <th className="px-4 py-3">Description</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line/60">
              {snippets.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-4 py-12 text-center text-muted">No announcements or snippets yet.</td>
                </tr>
              ) : (
                snippets.map((item) => (
                  <tr key={item.id} className="hover:bg-sand/25">
                    <td className="px-4 py-3 font-mono font-semibold text-ink">{item.name}</td>
                    <td className="px-4 py-3 max-w-md truncate text-ink">{item.value}</td>
                    <td className="px-4 py-3 text-muted">{item.description || '—'}</td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => setSnippetModal({ mode: 'edit', data: { ...item } })}
                          className="rounded p-1.5 text-muted hover:bg-sand hover:text-ink"
                        >
                          <Pencil size={15} />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteSnippet(item)}
                          className="rounded p-1.5 text-danger hover:bg-red-50"
                        >
                          <Trash2 size={15} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}

      {/* Tab 3: Social Links */}
      {activeTab === 'social' && (
        <div className="card overflow-hidden shadow-xs">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-line bg-paper font-semibold text-muted">
              <tr>
                <th className="px-4 py-3">Platform</th>
                <th className="px-4 py-3">URL</th>
                <th className="px-4 py-3">Order</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line/60">
              {socialLinks.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-12 text-center text-muted">No social links configured yet.</td>
                </tr>
              ) : (
                socialLinks.map((link) => (
                  <tr key={link.id} className="hover:bg-sand/25">
                    <td className="px-4 py-3 font-semibold capitalize text-ink">{link.platform}</td>
                    <td className="px-4 py-3 text-terracotta underline break-all">{link.url}</td>
                    <td className="px-4 py-3 font-mono text-muted">{link.display_order}</td>
                    <td className="px-4 py-3">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                          link.is_active ? 'bg-emerald-100 text-emerald-800' : 'bg-sand text-muted'
                        }`}
                      >
                        {link.is_active ? 'Active' : 'Inactive'}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => setSocialModal({ mode: 'edit', data: { ...link } })}
                          className="rounded p-1.5 text-muted hover:bg-sand hover:text-ink"
                        >
                          <Pencil size={15} />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteSocial(link)}
                          className="rounded p-1.5 text-danger hover:bg-red-50"
                        >
                          <Trash2 size={15} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}

      {/* Tab 4: Contact Enquiries Inbox */}
      {activeTab === 'inquiries' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-xs text-muted">
              Messages submitted from the public <span className="font-mono">/contact-us</span> page are stored safely in PostgreSQL even before SMTP email is configured.
            </p>
            <div className="flex flex-wrap gap-1.5">
              {['ALL', 'NEW', 'IN_PROGRESS', 'RESOLVED'].map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => setInquiryFilter(st)}
                  className={`rounded-full px-3 py-1 text-[11px] font-semibold border transition-colors ${
                    inquiryFilter === st
                      ? 'bg-ink text-paper border-ink'
                      : 'bg-paper text-muted border-line hover:text-ink'
                  }`}
                >
                  {st.replace('_', ' ')}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-3">
            {filteredInquiries.length === 0 ? (
              <div className="card p-10 text-center text-xs text-muted">
                No contact enquiries match this filter.
              </div>
            ) : (
              filteredInquiries.map((inq) => (
                <div key={inq.id} className="card p-5 space-y-3 shadow-xs">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="space-y-0.5 min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-bold text-ink">#{inq.id}</span>
                        <span className="font-semibold text-sm text-ink">{inq.subject || 'General Enquiry'}</span>
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold ${
                            inq.status === 'RESOLVED'
                              ? 'bg-emerald-100 text-emerald-800'
                              : inq.status === 'IN_PROGRESS'
                              ? 'bg-amber-100 text-amber-800'
                              : 'bg-terracotta/15 text-terracotta'
                          }`}
                        >
                          {inq.status.replace('_', ' ')}
                        </span>
                      </div>
                      <p className="text-xs text-muted">
                        <strong className="text-ink">{inq.full_name}</strong> ({inq.email})
                        {inq.order_id && <> • Order: <span className="font-mono font-semibold text-ink">{inq.order_id}</span></>}
                        {inq.created_at && <> • {new Date(inq.created_at).toLocaleString('en-IN')}</>}
                      </p>
                    </div>
                    <select
                      aria-label={`Status for enquiry #${inq.id}`}
                      value={inq.status}
                      onChange={(e) => handleInquiryStatus(inq, e.target.value)}
                      className="field !w-auto !py-1.5 !text-xs font-semibold"
                    >
                      <option value="NEW">New</option>
                      <option value="IN_PROGRESS">In Progress</option>
                      <option value="RESOLVED">Resolved</option>
                    </select>
                  </div>
                  <p className="rounded-lg bg-sand/30 border border-line/60 p-3 text-xs text-ink whitespace-pre-wrap leading-relaxed">
                    {inq.message}
                  </p>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* Block Modal */}
      {blockModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 p-4 backdrop-blur-xs">
          <form onSubmit={handleSaveBlock} className="w-full max-w-2xl rounded-xl border border-line bg-paper p-6 shadow-xl space-y-4 max-h-[90vh] overflow-y-auto">
            <h3 className="font-serif text-xl text-ink">
              {blockModal.mode === 'edit' ? 'Edit Content Block' : 'Create Content Block'}
            </h3>
            <div>
              <label className="label">Key (alphanumeric & underscores) *</label>
              <input
                className="field font-mono"
                list="suggested-content-keys"
                value={blockModal.data.key}
                disabled={blockModal.mode === 'edit'}
                onChange={(e) => setBlockModal((m) => ({ ...m, data: { ...m.data, key: e.target.value } }))}
                required
              />
              <datalist id="suggested-content-keys">
                {SUGGESTED_KEYS.map(([k, label]) => (
                  <option key={k} value={k}>{label}</option>
                ))}
              </datalist>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div>
                <label className="label">English Title *</label>
                <input
                  className="field"
                  value={blockModal.data.title_en}
                  onChange={(e) => setBlockModal((m) => ({ ...m, data: { ...m.data, title_en: e.target.value } }))}
                  required
                />
              </div>
              <div>
                <label className="label">Bengali Title (optional)</label>
                <input
                  className="field font-bangla"
                  value={blockModal.data.title_bn}
                  onChange={(e) => setBlockModal((m) => ({ ...m, data: { ...m.data, title_bn: e.target.value } }))}
                />
              </div>
            </div>
            <div>
              <label className="label">English Content *</label>
              <div className="mb-1.5 flex flex-wrap items-center gap-1.5 text-[11px]">
                <span className="text-muted">Insert dynamic shipping placeholder:</span>
                {SHIPPING_PLACEHOLDERS.map((ph) => (
                  <button
                    key={ph}
                    type="button"
                    onClick={() => setBlockModal((m) => ({
                      ...m,
                      data: { ...m.data, content_en: `${m.data.content_en || ''}${m.data.content_en ? ' ' : ''}${ph}` },
                    }))}
                    className="rounded border border-line bg-paper px-1.5 py-0.5 font-mono text-[10px] font-semibold text-terracotta hover:bg-sand"
                  >
                    {ph}
                  </button>
                ))}
              </div>
              <textarea
                rows={4}
                className="field"
                value={blockModal.data.content_en}
                onChange={(e) => setBlockModal((m) => ({ ...m, data: { ...m.data, content_en: e.target.value } }))}
                required
              />
              {String(blockModal.data.content_en || '').includes('{{') && (
                <div className="mt-2 rounded-lg border border-line bg-paper p-2.5 text-xs text-ink">
                  <span className="block text-[10px] font-bold uppercase tracking-wider text-muted mb-1">
                    Live Placeholder Preview
                  </span>
                  <p className="whitespace-pre-wrap">{previewPlaceholders(blockModal.data.content_en, shippingSettings)}</p>
                </div>
              )}
            </div>
            <div>
              <label className="label">Bengali Content (optional)</label>
              <textarea
                rows={3}
                className="field font-bangla"
                value={blockModal.data.content_bn}
                onChange={(e) => setBlockModal((m) => ({ ...m, data: { ...m.data, content_bn: e.target.value } }))}
              />
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
              <div>
                <label className="label">Effective Date (optional)</label>
                <input
                  type="date"
                  className="field"
                  value={blockModal.data.effective_date || ''}
                  onChange={(e) => setBlockModal((m) => ({ ...m, data: { ...m.data, effective_date: e.target.value } }))}
                />
              </div>
              <label className="flex items-center gap-2 pt-5 text-xs font-medium text-ink cursor-pointer">
                <input
                  type="checkbox"
                  checked={Boolean(blockModal.data.is_published)}
                  onChange={(e) => setBlockModal((m) => ({ ...m, data: { ...m.data, is_published: e.target.checked } }))}
                  className="h-4 w-4 accent-terracotta"
                />
                Published publicly (uncheck to save as Draft)
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setBlockModal(null)} disabled={saving} className="btn btn-outline btn-sm">
                Cancel
              </button>
              <button type="submit" disabled={saving} className="btn btn-primary btn-sm">
                {saving ? 'Saving…' : 'Save Content'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Snippet Modal */}
      {snippetModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 p-4 backdrop-blur-xs">
          <form onSubmit={handleSaveSnippet} className="w-full max-w-md rounded-xl border border-line bg-paper p-6 shadow-xl space-y-4">
            <h3 className="font-serif text-xl text-ink">
              {snippetModal.mode === 'edit' ? 'Edit Snippet' : 'New Snippet / Announcement'}
            </h3>
            <div>
              <label className="label">Name *</label>
              <input
                className="field font-mono"
                value={snippetModal.data.name}
                disabled={snippetModal.mode === 'edit'}
                onChange={(e) => setSnippetModal((m) => ({ ...m, data: { ...m.data, name: e.target.value } }))}
                required
              />
            </div>
            <div>
              <label className="label">Value *</label>
              <textarea
                rows={3}
                className="field"
                value={snippetModal.data.value}
                onChange={(e) => setSnippetModal((m) => ({ ...m, data: { ...m.data, value: e.target.value } }))}
                required
              />
            </div>
            <div>
              <label className="label">Description</label>
              <input
                className="field"
                value={snippetModal.data.description}
                onChange={(e) => setSnippetModal((m) => ({ ...m, data: { ...m.data, description: e.target.value } }))}
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setSnippetModal(null)} disabled={saving} className="btn btn-outline btn-sm">
                Cancel
              </button>
              <button type="submit" disabled={saving} className="btn btn-primary btn-sm">
                {saving ? 'Saving…' : 'Save'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Social Link Modal */}
      {socialModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 p-4 backdrop-blur-xs">
          <form onSubmit={handleSaveSocial} className="w-full max-w-md rounded-xl border border-line bg-paper p-6 shadow-xl space-y-4">
            <h3 className="font-serif text-xl text-ink">
              {socialModal.mode === 'edit' ? 'Edit Social Link' : 'Add Social Link'}
            </h3>
            <div>
              <label className="label">Platform *</label>
              <select
                className="field"
                value={socialModal.data.platform}
                disabled={socialModal.mode === 'edit'}
                onChange={(e) => setSocialModal((m) => ({ ...m, data: { ...m.data, platform: e.target.value } }))}
              >
                {PLATFORMS.map((p) => (
                  <option key={p} value={p}>{p}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="label">HTTPS URL *</label>
              <input
                type="url"
                className="field"
                value={socialModal.data.url}
                onChange={(e) => setSocialModal((m) => ({ ...m, data: { ...m.data, url: e.target.value } }))}
                placeholder="https://instagram.com/..."
                required
              />
            </div>
            <div className="flex items-center justify-between gap-4">
              <div className="flex-1">
                <label className="label">Display Order</label>
                <input
                  type="number"
                  min="0"
                  className="field"
                  value={socialModal.data.display_order}
                  onChange={(e) => setSocialModal((m) => ({ ...m, data: { ...m.data, display_order: e.target.value } }))}
                />
              </div>
              <label className="inline-flex items-center gap-2 pt-5 text-xs font-medium text-ink cursor-pointer">
                <input
                  type="checkbox"
                  checked={Boolean(socialModal.data.is_active)}
                  onChange={(e) => setSocialModal((m) => ({ ...m, data: { ...m.data, is_active: e.target.checked } }))}
                  className="h-4 w-4 accent-terracotta"
                />
                Active
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setSocialModal(null)} disabled={saving} className="btn btn-outline btn-sm">
                Cancel
              </button>
              <button type="submit" disabled={saving} className="btn btn-primary btn-sm">
                {saving ? 'Saving…' : 'Save Link'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Structured Announcement Modal */}
      {announcementModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 p-4 backdrop-blur-xs">
          <form onSubmit={handleSaveAnnouncement} className="w-full max-w-xl rounded-xl border border-line bg-paper p-6 shadow-xl space-y-3.5 max-h-[92vh] overflow-y-auto text-xs">
            <h3 className="font-serif text-xl text-ink">
              {announcementModal.mode === 'edit' ? 'Edit Announcement' : 'New Announcement / Maintenance Notice'}
            </h3>
            <div>
              <label className="label">Title *</label>
              <input required className="field" value={announcementModal.data.title} onChange={(e) => setAnnouncementModal((m) => ({ ...m, data: { ...m.data, title: e.target.value } }))} />
            </div>
            <div>
              <label className="label">Content *</label>
              <textarea required rows={3} className="field" value={announcementModal.data.content} onChange={(e) => setAnnouncementModal((m) => ({ ...m, data: { ...m.data, content: e.target.value } }))} />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="label">Type</label>
                <select className="field" value={announcementModal.data.announcement_type} onChange={(e) => setAnnouncementModal((m) => ({ ...m, data: { ...m.data, announcement_type: e.target.value } }))}>
                  {ANNOUNCEMENT_TYPES.map(([val, label]) => <option key={val} value={val}>{label}</option>)}
                </select>
              </div>
              <div>
                <label className="label">Display Location</label>
                <select className="field" value={announcementModal.data.display_location} onChange={(e) => setAnnouncementModal((m) => ({ ...m, data: { ...m.data, display_location: e.target.value } }))}>
                  {ANNOUNCEMENT_LOCATIONS.map(([val, label]) => <option key={val} value={val}>{label}</option>)}
                </select>
              </div>
              <div>
                <label className="label">Start Date/Time (optional)</label>
                <input type="datetime-local" className="field" value={announcementModal.data.start_at || ''} onChange={(e) => setAnnouncementModal((m) => ({ ...m, data: { ...m.data, start_at: e.target.value } }))} />
              </div>
              <div>
                <label className="label">End Date/Time (optional)</label>
                <input type="datetime-local" className="field" value={announcementModal.data.end_at || ''} onChange={(e) => setAnnouncementModal((m) => ({ ...m, data: { ...m.data, end_at: e.target.value } }))} />
              </div>
              <div>
                <label className="label">Scheduled Window Text (for maintenance)</label>
                <input className="field" placeholder="e.g. Sun, 2:00 AM – 4:00 AM IST" value={announcementModal.data.scheduled_window_text || ''} onChange={(e) => setAnnouncementModal((m) => ({ ...m, data: { ...m.data, scheduled_window_text: e.target.value } }))} />
              </div>
              <div>
                <label className="label">Priority (higher shows first)</label>
                <input type="number" className="field" value={announcementModal.data.priority} onChange={(e) => setAnnouncementModal((m) => ({ ...m, data: { ...m.data, priority: e.target.value } }))} />
              </div>
              <div>
                <label className="label">Link URL (optional)</label>
                <input className="field" placeholder="/shop or https://..." value={announcementModal.data.link_url || ''} onChange={(e) => setAnnouncementModal((m) => ({ ...m, data: { ...m.data, link_url: e.target.value } }))} />
              </div>
              <div>
                <label className="label">Link Label</label>
                <input className="field" placeholder="Learn more" value={announcementModal.data.link_text || ''} onChange={(e) => setAnnouncementModal((m) => ({ ...m, data: { ...m.data, link_text: e.target.value } }))} />
              </div>
            </div>
            <div className="flex flex-wrap gap-5 pt-1">
              <label className="inline-flex items-center gap-2 font-medium text-ink cursor-pointer">
                <input type="checkbox" className="h-4 w-4 accent-terracotta" checked={Boolean(announcementModal.data.is_active)} onChange={(e) => setAnnouncementModal((m) => ({ ...m, data: { ...m.data, is_active: e.target.checked } }))} />
                Active (Published)
              </label>
              <label className="inline-flex items-center gap-2 font-medium text-ink cursor-pointer">
                <input type="checkbox" className="h-4 w-4 accent-terracotta" checked={Boolean(announcementModal.data.is_dismissible)} onChange={(e) => setAnnouncementModal((m) => ({ ...m, data: { ...m.data, is_dismissible: e.target.checked } }))} />
                Allow customer to dismiss
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setAnnouncementModal(null)} disabled={saving} className="btn btn-outline btn-sm">Cancel</button>
              <button type="submit" disabled={saving} className="btn btn-primary btn-sm">{saving ? 'Saving…' : 'Save Announcement'}</button>
            </div>
          </form>
        </div>
      )}

      {/* Promotional Banner Modal */}
      {promoModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 p-4 backdrop-blur-xs">
          <form onSubmit={handleSavePromo} className="w-full max-w-xl rounded-xl border border-line bg-paper p-6 shadow-xl space-y-3.5 max-h-[92vh] overflow-y-auto text-xs">
            <h3 className="font-serif text-xl text-ink">
              {promoModal.mode === 'edit' ? 'Edit Offer Banner' : 'New Promotional Banner / Ribbon'}
            </h3>
            <div>
              <label className="label">Promotional Text *</label>
              <input required className="field" placeholder="e.g. SPECIAL OFFER — UP TO 30% OFF" value={promoModal.data.promo_text} onChange={(e) => setPromoModal((m) => ({ ...m, data: { ...m.data, promo_text: e.target.value } }))} />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="label">Display Location</label>
                <select className="field" value={promoModal.data.display_location} onChange={(e) => setPromoModal((m) => ({ ...m, data: { ...m.data, display_location: e.target.value } }))}>
                  {PROMO_LOCATIONS.map(([val, label]) => <option key={val} value={val}>{label}</option>)}
                </select>
              </div>
              <div>
                <label className="label">Theme Color</label>
                <select className="field" value={promoModal.data.bg_style} onChange={(e) => setPromoModal((m) => ({ ...m, data: { ...m.data, bg_style: e.target.value } }))}>
                  {PROMO_STYLES.map(([val, label]) => <option key={val} value={val}>{label}</option>)}
                </select>
              </div>
              <div>
                <label className="label">Link URL (optional)</label>
                <input className="field" placeholder="/collections or /shop" value={promoModal.data.link_url || ''} onChange={(e) => setPromoModal((m) => ({ ...m, data: { ...m.data, link_url: e.target.value } }))} />
              </div>
              <div>
                <label className="label">Link Button Text</label>
                <input className="field" placeholder="Shop Now" value={promoModal.data.link_text || ''} onChange={(e) => setPromoModal((m) => ({ ...m, data: { ...m.data, link_text: e.target.value } }))} />
              </div>
              <div>
                <label className="label">Start Date/Time (optional)</label>
                <input type="datetime-local" className="field" value={promoModal.data.start_at || ''} onChange={(e) => setPromoModal((m) => ({ ...m, data: { ...m.data, start_at: e.target.value } }))} />
              </div>
              <div>
                <label className="label">End Date/Time (optional)</label>
                <input type="datetime-local" className="field" value={promoModal.data.end_at || ''} onChange={(e) => setPromoModal((m) => ({ ...m, data: { ...m.data, end_at: e.target.value } }))} />
              </div>
              <div>
                <label className="label">Priority</label>
                <input type="number" className="field" value={promoModal.data.priority} onChange={(e) => setPromoModal((m) => ({ ...m, data: { ...m.data, priority: e.target.value } }))} />
              </div>
            </div>
            <div className="rounded-lg border border-line bg-linen p-3 space-y-2">
              <label className="inline-flex items-center gap-2 font-semibold text-ink cursor-pointer">
                <input type="checkbox" className="h-4 w-4 accent-terracotta" checked={Boolean(promoModal.data.timer_enabled)} onChange={(e) => setPromoModal((m) => ({ ...m, data: { ...m.data, timer_enabled: e.target.checked } }))} />
                Enable Countdown Timer
              </label>
              {promoModal.data.timer_enabled && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                  <div>
                    <label className="label">Expiration Date &amp; Time *</label>
                    <input type="datetime-local" required className="field" value={promoModal.data.expires_at || ''} onChange={(e) => setPromoModal((m) => ({ ...m, data: { ...m.data, expires_at: e.target.value } }))} />
                  </div>
                  <label className="inline-flex items-center gap-2 pt-5 font-medium text-ink cursor-pointer">
                    <input type="checkbox" className="h-4 w-4 accent-terracotta" checked={Boolean(promoModal.data.hide_when_expired)} onChange={(e) => setPromoModal((m) => ({ ...m, data: { ...m.data, hide_when_expired: e.target.checked } }))} />
                    Hide automatically when expired
                  </label>
                </div>
              )}
            </div>
            <label className="inline-flex items-center gap-2 font-medium text-ink cursor-pointer">
              <input type="checkbox" className="h-4 w-4 accent-terracotta" checked={Boolean(promoModal.data.is_active)} onChange={(e) => setPromoModal((m) => ({ ...m, data: { ...m.data, is_active: e.target.checked } }))} />
              Active (Published)
            </label>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setPromoModal(null)} disabled={saving} className="btn btn-outline btn-sm">Cancel</button>
              <button type="submit" disabled={saving} className="btn btn-primary btn-sm">{saving ? 'Saving…' : 'Save Offer Banner'}</button>
            </div>
          </form>
        </div>
      )}

      {deleteDialog && (
        <DeleteConfirmationModal
          title={deleteDialog.title}
          message={deleteDialog.message}
          confirmText="Yes, Delete"
          cancelText="Cancel"
          loading={deleting}
          onConfirm={deleteDialog.onConfirm}
          onCancel={() => setDeleteDialog(null)}
        />
      )}
    </div>
  );
}
