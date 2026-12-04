import { useState, useEffect } from 'react';
import api from '../api';
import { Tag, Plus, CheckCircle, XCircle } from 'lucide-react';

export default function Promos() {
  const [promos, setPromos] = useState([]);
  const [loading, setLoading] = useState(true);
  const [code, setCode] = useState('');
  const [discount, setDiscount] = useState('');

  const fetchPromos = async () => {
    try {
      const res = await api.get('/admin/promo_codes');
      setPromos(res.data.promo_codes);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchPromos();
  }, []);

  const handleCreate = async (e) => {
    e.preventDefault();
    if (!code || !discount) return;
    
    try {
      await api.post('/admin/promo_codes', {
        code: code.toUpperCase(),
        discount_percentage: parseFloat(discount)
      });
      setCode('');
      setDiscount('');
      fetchPromos();
      alert('Promo code created successfully!');
    } catch (err) {
      alert('Failed to create promo code. It might already exist.');
    }
  };

  return (
    <div>
      <div style={{ display: 'flex', alignItems: 'center', gap: '1rem', marginBottom: '2rem' }}>
        <div style={{ width: '50px', height: '50px', borderRadius: '12px', background: 'rgba(139, 92, 246, 0.1)', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--accent-secondary)' }}>
          <Tag size={28} />
        </div>
        <div>
          <h2 style={{ margin: 0 }}>Promo Codes</h2>
          <p style={{ margin: '0.25rem 0 0 0', color: 'var(--text-secondary)' }}>Manage passenger discounts and promotional campaigns.</p>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '2rem' }}>
        
        {/* Create Form */}
        <div className="glass-card">
          <h3 style={{ marginBottom: '1.5rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <Plus size={20} color="var(--accent-primary)" /> Create New Promo
          </h3>
          <form onSubmit={handleCreate} style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
            <div>
              <label style={{ display: 'block', marginBottom: '0.5rem', color: 'var(--text-secondary)', fontSize: '0.9rem' }}>Promo Code (e.g. NEWYEAR50)</label>
              <input 
                type="text" 
                className="input-field" 
                value={code}
                onChange={(e) => setCode(e.target.value)}
                placeholder="Enter Code"
                style={{ width: '100%', textTransform: 'uppercase' }}
                required
              />
            </div>
            <div>
              <label style={{ display: 'block', marginBottom: '0.5rem', color: 'var(--text-secondary)', fontSize: '0.9rem' }}>Discount Percentage (%)</label>
              <input 
                type="number" 
                className="input-field" 
                value={discount}
                onChange={(e) => setDiscount(e.target.value)}
                placeholder="e.g. 15"
                min="1"
                max="100"
                style={{ width: '100%' }}
                required
              />
            </div>
            <button type="submit" className="btn btn-primary" style={{ marginTop: '1rem', justifyContent: 'center' }}>
              Create Promo Code
            </button>
          </form>
        </div>

        {/* List */}
        <div className="glass-card">
          <h3 style={{ marginBottom: '1.5rem' }}>Active Promo Codes</h3>
          {loading ? (
            <p>Loading...</p>
          ) : promos.length === 0 ? (
            <p style={{ color: 'var(--text-secondary)' }}>No promo codes available.</p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              {promos.map(promo => (
                <div key={promo.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '1rem', background: 'var(--bg-tertiary)', borderRadius: 'var(--radius-md)', borderLeft: `4px solid ${promo.is_active ? 'var(--success)' : 'var(--danger)'}` }}>
                  <div>
                    <h4 style={{ margin: 0, fontFamily: 'monospace', fontSize: '1.2rem', color: 'var(--accent-secondary)' }}>{promo.code}</h4>
                    <p style={{ margin: '0.25rem 0 0 0', color: 'var(--text-secondary)', fontSize: '0.85rem' }}>Created: {new Date(promo.created_at).toLocaleDateString()}</p>
                  </div>
                  <div style={{ textAlign: 'right' }}>
                    <h3 style={{ margin: 0, color: 'var(--success)' }}>{promo.discount_percentage}% OFF</h3>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.25rem', justifyContent: 'flex-end', marginTop: '0.25rem' }}>
                      {promo.is_active ? <CheckCircle size={14} color="var(--success)" /> : <XCircle size={14} color="var(--danger)" />}
                      <span style={{ fontSize: '0.75rem', color: promo.is_active ? 'var(--success)' : 'var(--danger)' }}>
                        {promo.is_active ? 'Active' : 'Inactive'}
                      </span>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

      </div>
    </div>
  );
}
