import { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  FileText,
  Globe,
  Link2,
  Mail,
  Pencil,
  Plus,
  RefreshCw,
  Trash2,
} from 'lucide-react';
import DeleteConfirmationModal from '../components/DeleteConfirmationModal.jsx';
import { contentApi } from '../services/contentApi';
import { getApiErrorMessage } from '../services/api';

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

export default function ContentManager() {
  const [activeTab, setActiveTab] = useState('blocks'); // 'blocks' | 'snippets' | 'social' | 'inquiries'
  const [blocks, setBlocks] = useState([]);
  const [snippets, setSnippets] = useState([]);
  const [socialLinks, setSocialLinks] = useState([]);
  const [inquiries, setInquiries] = useState([]);
  const [inquiryFilter, setInquiryFilter] = useState('ALL');
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState(null);

  // Block modal
  const [blockModal, setBlockModal] = useState(null); // null or { mode: 'create'|'edit', data }
  // Snippet modal
  const [snippetModal, setSnippetModal] = useState(null);
  // Social modal
  const [socialModal, setSocialModal] = useState(null);
  const [saving, setSaving] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [b, s, l, inq] = await Promise.all([
        contentApi.getBlocks(),
        contentApi.getSiteSettings(),
        contentApi.getSocialLinks(),
        contentApi.getInquiries().catch(() => []),
      ]);
      setBlocks(b);
      setSnippets(s);
      setSocialLinks(l);
      setInquiries(inq);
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
      message: `Are you sure you want to delete content block "${block.key}"? You will have 30 seconds to undo this operation after confirmation.`,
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
      message: `Are you sure you want to delete setting "${snippet.name}"? You will have 30 seconds to undo this operation after confirmation.`,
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
      message: `Are you sure you want to delete the "${link.platform}" link? You will have 30 seconds to undo this operation after confirmation.`,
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
              <textarea
                rows={4}
                className="field"
                value={blockModal.data.content_en}
                onChange={(e) => setBlockModal((m) => ({ ...m, data: { ...m.data, content_en: e.target.value } }))}
                required
              />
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
