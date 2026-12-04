import { useState, useEffect } from 'react';
import api, { resolveAssetUrl } from '../api';
import { CreditCard, AlertTriangle, CheckCircle, Search, Clock, FileText, XCircle } from 'lucide-react';

export default function Payments() {
  const [drivers, setDrivers] = useState([]);
  const [pendingPayments, setPendingPayments] = useState([]);
  const [loading, setLoading] = useState(true);
  
  // History modal
  const [showHistory, setShowHistory] = useState(false);
  const [selectedDriver, setSelectedDriver] = useState(null);
  const [history, setHistory] = useState([]);
  
  // Receipt modal
  const [showReceipt, setShowReceipt] = useState(false);
  const [selectedReceipt, setSelectedReceipt] = useState(null);

  const fetchDuePayments = async () => {
    try {
      const res = await api.get('/admin/payments/due');
      setDrivers(res.data.drivers);
    } catch (err) {
      console.error(err);
    }
  };

  const fetchPendingPayments = async () => {
    try {
      const res = await api.get('/api/payments/pending');
      setPendingPayments(res.data.payments);
    } catch (err) {
      console.error(err);
    }
  };

  const fetchData = async () => {
    setLoading(true);
    await Promise.all([fetchDuePayments(), fetchPendingPayments()]);
    setLoading(false);
  };

  useEffect(() => {
    fetchData();
  }, []);

  const handleRequestPayment = async (driverId) => {
    try {
      await api.post(`/admin/drivers/${driverId}/request_payment`);
      alert('Payment reminder sent to driver.');
      fetchDuePayments();
    } catch (err) {
      alert('Failed to request payment');
    }
  };

  const handleSettlePayment = async (driverId) => {
    if(!window.confirm("Confirm that this driver has settled their payment manually?")) return;
    try {
      await api.post(`/admin/drivers/${driverId}/settle_payment`);
      alert('Payment marked as settled.');
      fetchDuePayments();
    } catch (err) {
      alert('Failed to settle payment');
    }
  };

  const verifyPayment = async (paymentId, action) => {
    try {
      await api.put(`/api/payments/verify`, { payment_id: paymentId, action });
      alert(`Payment ${action}d successfully`);
      fetchData();
    } catch (err) {
      alert(`Failed to ${action} payment`);
    }
  };

  const viewHistory = async (driver) => {
    setSelectedDriver(driver);
    setShowHistory(true);
    try {
      const res = await api.get(`/admin/drivers/${driver.id}/payments`);
      setHistory(res.data.history);
    } catch (e) {
      console.error(e);
      setHistory([]);
    }
  };

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '2rem' }}>
        <h1 className="text-gradient" style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', fontSize: '2rem' }}>
          <CreditCard size={32} color="var(--accent-primary)" />
          Payments & Subscriptions
        </h1>
      </div>

      <div className="glass-card" style={{ marginBottom: '2rem' }}>
        <h3 style={{ marginBottom: '1.5rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <FileText color="var(--accent-primary)" /> Pending Receipt Verifications
        </h3>
        
        {loading ? <p>Loading...</p> : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left' }}>
              <thead>
                <tr style={{ borderBottom: '1px solid var(--border-color)', color: 'var(--text-secondary)' }}>
                  <th style={{ padding: '1rem' }}>Driver</th>
                  <th style={{ padding: '1rem' }}>Date Uploaded</th>
                  <th style={{ padding: '1rem' }}>Amount</th>
                  <th style={{ padding: '1rem' }}>Receipt</th>
                  <th style={{ padding: '1rem' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {pendingPayments.map(p => (
                  <tr key={p.id} style={{ borderBottom: '1px solid var(--border-color)' }}>
                    <td style={{ padding: '1rem' }}>
                      <div style={{ fontWeight: '500' }}>{p.driver_name}</div>
                      <div style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>{p.driver_id}</div>
                    </td>
                    <td style={{ padding: '1rem' }}>{new Date(p.created_at).toLocaleString()}</td>
                    <td style={{ padding: '1rem', color: 'var(--success)', fontWeight: 'bold' }}>Rs. {p.amount}</td>
                    <td style={{ padding: '1rem' }}>
                      <button className="btn btn-secondary" onClick={() => { setSelectedReceipt(resolveAssetUrl(p.receipt_image_url)); setShowReceipt(true); }}>
                        View Receipt
                      </button>
                    </td>
                    <td style={{ padding: '1rem' }}>
                      <div style={{ display: 'flex', gap: '0.5rem' }}>
                        <button className="btn btn-success" onClick={() => verifyPayment(p.id, 'approve')}>
                          <CheckCircle size={16} /> Approve
                        </button>
                        <button className="btn btn-danger" onClick={() => verifyPayment(p.id, 'reject')}>
                          <XCircle size={16} /> Reject
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {pendingPayments.length === 0 && (
                  <tr>
                    <td colSpan="5" style={{ padding: '2rem', textAlign: 'center', color: 'var(--text-secondary)' }}>No pending payments to verify.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="glass-card">
        <h3 style={{ marginBottom: '1.5rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <AlertTriangle color="var(--warning)" /> Upcoming Renewals & Overdue Payments
        </h3>
        
        {loading ? <p>Loading...</p> : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left' }}>
              <thead>
                <tr style={{ borderBottom: '1px solid var(--border-color)', color: 'var(--text-secondary)' }}>
                  <th style={{ padding: '1rem' }}>Driver</th>
                  <th style={{ padding: '1rem' }}>Vehicle</th>
                  <th style={{ padding: '1rem' }}>Status</th>
                  <th style={{ padding: '1rem' }}>Expires In</th>
                  <th style={{ padding: '1rem' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {drivers.map(d => (
                  <tr key={d.id} style={{ borderBottom: '1px solid var(--border-color)', background: d.payment_due ? 'rgba(239, 68, 68, 0.05)' : 'transparent' }}>
                    <td style={{ padding: '1rem' }}>
                      <div style={{ fontWeight: '500' }}>{d.name}</div>
                      <div style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>{d.id} | {d.phone}</div>
                    </td>
                    <td style={{ padding: '1rem' }}>{d.vehicle_type} ({d.vehicle_plate})</td>
                    <td style={{ padding: '1rem' }}>
                      {d.payment_due ? (
                        <span className="badge badge-danger">Overdue</span>
                      ) : (
                        <span className="badge badge-approved">Active</span>
                      )}
                    </td>
                    <td style={{ padding: '1rem' }}>
                      {d.days_left === -999 ? (
                        <span style={{ color: 'var(--danger)' }}>Never Paid</span>
                      ) : d.days_left <= 0 ? (
                        <span style={{ color: 'var(--danger)', fontWeight: 'bold' }}>Expired</span>
                      ) : d.days_left <= 7 ? (
                        <span style={{ color: 'var(--warning)', fontWeight: 'bold' }}>{d.days_left} Days</span>
                      ) : (
                        <span style={{ color: 'var(--success)' }}>{d.days_left} Days</span>
                      )}
                    </td>
                    <td style={{ padding: '1rem' }}>
                      <div style={{ display: 'flex', gap: '0.5rem' }}>
                        <button className="btn btn-secondary" onClick={() => viewHistory(d)} title="View History">
                          <Clock size={16} />
                        </button>
                        {d.payment_due ? (
                          <button className="btn btn-success" onClick={() => handleSettlePayment(d.id)} title="Mark Settled">
                            <CheckCircle size={16} />
                          </button>
                        ) : (
                          <button className="btn btn-warning" onClick={() => handleRequestPayment(d.id)} title="Request Payment">
                            <AlertTriangle size={16} />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
                {drivers.length === 0 && (
                  <tr>
                    <td colSpan="5" style={{ padding: '2rem', textAlign: 'center', color: 'var(--text-secondary)' }}>No drivers found.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {showHistory && (
        <div className="modal-overlay" onClick={() => setShowHistory(false)}>
          <div className="modal-content" onClick={e => e.stopPropagation()} style={{ maxWidth: '600px' }}>
            <h3 style={{ marginBottom: '1.5rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <Clock /> Payment History: {selectedDriver?.name}
            </h3>
            
            {history.length > 0 ? (
              <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', marginTop: '1rem' }}>
                <thead>
                  <tr style={{ borderBottom: '1px solid var(--border-color)', color: 'var(--text-secondary)' }}>
                    <th style={{ padding: '0.75rem' }}>Date</th>
                    <th style={{ padding: '0.75rem' }}>Amount</th>
                    <th style={{ padding: '0.75rem' }}>Notes</th>
                  </tr>
                </thead>
                <tbody>
                  {history.map(h => (
                    <tr key={h.id} style={{ borderBottom: '1px solid var(--border-color)' }}>
                      <td style={{ padding: '0.75rem' }}>{new Date(h.payment_date).toLocaleString()}</td>
                      <td style={{ padding: '0.75rem', color: 'var(--success)', fontWeight: 'bold' }}>Rs. {h.amount}</td>
                      <td style={{ padding: '0.75rem' }}>
                         {h.receipt_image_url ? (
                           <a href={resolveAssetUrl(h.receipt_image_url)} target="_blank" rel="noreferrer" style={{ color: 'var(--accent-primary)' }}>View Receipt</a>
                         ) : (
                           h.notes || 'Manual Settlement'
                         )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p style={{ color: 'var(--text-secondary)' }}>No payment history found for this driver.</p>
            )}
            
            <button className="btn btn-secondary" onClick={() => setShowHistory(false)} style={{ marginTop: '1.5rem', width: '100%' }}>
              Close
            </button>
          </div>
        </div>
      )}

      {showReceipt && (
        <div style={{ position: 'fixed', top: 0, left: 0, right: 0, bottom: 0, background: 'rgba(0,0,0,0.9)', zIndex: 999, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center' }}>
          <div style={{ position: 'absolute', top: '20px', right: '20px', display: 'flex', gap: '1rem' }}>
            <a href={selectedReceipt} download="receipt.jpg" className="btn btn-success" style={{ textDecoration: 'none' }}>Download</a>
            <button onClick={() => setShowReceipt(false)} className="btn btn-danger">Close</button>
          </div>
          <img src={selectedReceipt} alt="Receipt" style={{ maxWidth: '90%', maxHeight: '90%', objectFit: 'contain' }} />
        </div>
      )}
    </div>
  );
}
