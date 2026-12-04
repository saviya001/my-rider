import { useState, useEffect } from 'react';
import api from '../api';
import { Settings as SettingsIcon, Save, Zap, AlertCircle } from 'lucide-react';

export default function Settings() {
  const [pricing, setPricing] = useState([]);
  const [settings, setSettings] = useState({ is_surge_enabled: true, manual_surge_multiplier: 1.0 });
  const [message, setMessage] = useState("");

  useEffect(() => {
    fetchSettings();
  }, []);

  const fetchSettings = async () => {
    try {
      const res = await api.get('/admin/settings');
      setPricing(res.data.pricing);
      setSettings(res.data.settings);
    } catch (err) {
      console.error(err);
    }
  };

  const updatePricing = async (vehicle_type, newFare, monthlyFee, waitingCharge) => {
    try {
      await api.post('/admin/settings/pricing', {
        vehicle_type,
        base_fare_per_km: parseFloat(newFare),
        monthly_subscription_fee: parseFloat(monthlyFee || 0),
        waiting_charge_per_min: parseFloat(waitingCharge || 0)
      });
      setMessage(`Updated ${vehicle_type} fare successfully!`);
      setTimeout(() => setMessage(""), 3000);
    } catch (err) {
      console.error(err);
      setMessage("Failed to update fare.");
    }
  };

  const updateSystemSettings = async () => {
    try {
      await api.post('/admin/settings/system', {
        is_surge_enabled: settings.is_surge_enabled,
        manual_surge_multiplier: parseFloat(settings.manual_surge_multiplier)
      });
      setMessage(`Updated system settings successfully!`);
      setTimeout(() => setMessage(""), 3000);
    } catch (err) {
      console.error(err);
      setMessage("Failed to update settings.");
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '2rem', paddingBottom: '2rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <h1 className="text-gradient" style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', fontSize: '2rem' }}>
          <SettingsIcon size={32} color="var(--accent-primary)" />
          System Settings
        </h1>
      </div>

      {message && (
        <div style={{
          padding: '1rem',
          borderRadius: 'var(--radius-md)',
          background: 'rgba(16, 185, 129, 0.1)',
          border: '1px solid var(--success)',
          color: 'var(--success)',
          display: 'flex',
          alignItems: 'center',
          gap: '0.5rem',
          fontWeight: '500'
        }}>
          <AlertCircle size={20} />
          {message}
        </div>
      )}

      <div style={{ display: 'grid', gridTemplateColumns: '1fr', gap: '2rem' }}>
        
        {/* Vehicle Pricing */}
        <div className="glass-card">
          <h2 style={{ marginBottom: '1.5rem', color: 'white', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            Base Fares, Subscriptions & Waiting Charges
          </h2>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '1rem' }}>
            {pricing.map((p) => (
              <div key={p.vehicle_type} style={{
                display: 'flex',
                flexDirection: 'column',
                gap: '1rem',
                background: 'var(--bg-tertiary)',
                padding: '1.5rem',
                borderRadius: 'var(--radius-md)',
                border: '1px solid var(--border-color)'
              }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid rgba(255,255,255,0.1)', paddingBottom: '0.5rem' }}>
                  <span style={{ color: 'var(--text-secondary)', fontWeight: '600', fontSize: '1.2rem' }}>
                    {p.vehicle_type}
                  </span>
                  <button 
                    onClick={() => updatePricing(p.vehicle_type, p.base_fare_per_km, p.monthly_subscription_fee, p.waiting_charge_per_min)}
                    className="btn btn-primary"
                    style={{ padding: '0.5rem 1rem' }}
                    title="Save Changes"
                  >
                    <Save size={18} /> Save
                  </button>
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
                  <div>
                    <label style={{ display: 'block', fontSize: '0.8rem', color: 'var(--text-secondary)', marginBottom: '0.3rem' }}>Base Fare (Per KM)</label>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                      <span style={{ color: 'var(--text-secondary)', fontWeight: '500' }}>Rs.</span>
                      <input 
                        type="number" 
                        value={p.base_fare_per_km}
                        onChange={(e) => {
                          const newPricing = pricing.map(item => 
                            item.vehicle_type === p.vehicle_type ? { ...item, base_fare_per_km: e.target.value } : item
                          );
                          setPricing(newPricing);
                        }}
                        className="input-field"
                        style={{ width: '100%' }}
                      />
                    </div>
                  </div>
                  
                  <div>
                    <label style={{ display: 'block', fontSize: '0.8rem', color: 'var(--text-secondary)', marginBottom: '0.3rem' }}>Monthly Subscription</label>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                      <span style={{ color: 'var(--text-secondary)', fontWeight: '500' }}>Rs.</span>
                      <input 
                        type="number" 
                        value={p.monthly_subscription_fee || 0}
                        onChange={(e) => {
                          const newPricing = pricing.map(item => 
                            item.vehicle_type === p.vehicle_type ? { ...item, monthly_subscription_fee: e.target.value } : item
                          );
                          setPricing(newPricing);
                        }}
                        className="input-field"
                        style={{ width: '100%' }}
                      />
                    </div>
                  </div>

                  <div style={{ gridColumn: '1 / -1' }}>
                    <label style={{ display: 'block', fontSize: '0.8rem', color: 'var(--text-secondary)', marginBottom: '0.3rem' }}>Waiting Charge (Per Minute)</label>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                      <span style={{ color: 'var(--text-secondary)', fontWeight: '500' }}>Rs.</span>
                      <input 
                        type="number" 
                        value={p.waiting_charge_per_min || 0}
                        onChange={(e) => {
                          const newPricing = pricing.map(item => 
                            item.vehicle_type === p.vehicle_type ? { ...item, waiting_charge_per_min: e.target.value } : item
                          );
                          setPricing(newPricing);
                        }}
                        className="input-field"
                        style={{ width: '100%' }}
                      />
                    </div>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Surge & Features */}
        <div className="glass-card">
          <h2 style={{ marginBottom: '1.5rem', color: 'white', display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            <Zap size={24} color="var(--warning)" />
            Surge Pricing
          </h2>
          
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
            
            <div style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              background: 'var(--bg-tertiary)',
              padding: '1.25rem',
              borderRadius: 'var(--radius-md)',
              border: '1px solid var(--border-color)'
            }}>
              <div>
                <h3 style={{ color: 'white', fontSize: '1.1rem', marginBottom: '0.25rem' }}>Enable Dynamic Surge</h3>
                <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem' }}>Automatically increase fares in high demand / rain areas</p>
              </div>
              <label style={{ position: 'relative', display: 'inline-flex', alignItems: 'center', cursor: 'pointer' }}>
                <input 
                  type="checkbox" 
                  checked={settings.is_surge_enabled}
                  onChange={(e) => setSettings({...settings, is_surge_enabled: e.target.checked})}
                  style={{ opacity: 0, width: 0, height: 0 }}
                />
                <div style={{
                  width: '56px',
                  height: '32px',
                  backgroundColor: settings.is_surge_enabled ? 'var(--accent-primary)' : 'var(--bg-primary)',
                  borderRadius: '32px',
                  border: '2px solid',
                  borderColor: settings.is_surge_enabled ? 'var(--accent-primary)' : 'var(--border-color)',
                  position: 'relative',
                  transition: 'var(--transition)'
                }}>
                  <div style={{
                    width: '24px',
                    height: '24px',
                    backgroundColor: 'white',
                    borderRadius: '50%',
                    position: 'absolute',
                    top: '2px',
                    left: settings.is_surge_enabled ? '26px' : '2px',
                    transition: 'var(--transition)',
                    boxShadow: '0 2px 4px rgba(0,0,0,0.2)'
                  }}></div>
                </div>
              </label>
            </div>

            <div style={{
              background: 'var(--bg-tertiary)',
              padding: '1.25rem',
              borderRadius: 'var(--radius-md)',
              border: '1px solid var(--border-color)'
            }}>
              <h3 style={{ color: 'white', fontSize: '1.1rem', marginBottom: '0.25rem' }}>Global Manual Surge Multiplier</h3>
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem', marginBottom: '1.25rem' }}>Force a global surge (e.g., 1.5x) for all areas. Standard is 1.0x.</p>
              
              <div style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
                <input 
                  type="number" 
                  step="0.1"
                  min="1.0"
                  value={settings.manual_surge_multiplier}
                  onChange={(e) => setSettings({...settings, manual_surge_multiplier: e.target.value})}
                  className="input-field"
                  style={{ flex: 1, padding: '0.75rem' }}
                />
                <button 
                  onClick={updateSystemSettings}
                  className="btn btn-primary"
                >
                  <Save size={20} />
                  Apply
                </button>
              </div>
            </div>

          </div>
        </div>

      </div>
    </div>
  );
}
