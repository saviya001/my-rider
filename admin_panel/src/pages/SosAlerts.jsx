import { useState, useEffect } from 'react';
import { AlertTriangle, CheckCircle, MapPin, Phone, User, Car, RefreshCw, Clock } from 'lucide-react';

import api from '../api';

export default function SosAlerts() {
  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState('all'); // 'all', 'active', 'resolved'

  const fetchAlerts = async () => {
    setLoading(true);
    try {
      const res = await api.get('/admin/sos_alerts');
      const data = res.data;
      setAlerts(Array.isArray(data) ? data : (data.alerts || []));
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAlerts();
    // Auto-refresh every 15 seconds
    const interval = setInterval(fetchAlerts, 15000);
    return () => clearInterval(interval);
  }, []);

  const resolveAlert = async (id) => {
    await api.post(`/admin/sos_alerts/${id}/resolve`);
    setAlerts(prev => prev.map(a => a.id === id ? { ...a, is_resolved: true } : a));
  };

  const filtered = alerts.filter(a => {
    if (filter === 'active') return !a.is_resolved;
    if (filter === 'resolved') return a.is_resolved;
    return true;
  });

  const activeCount = alerts.filter(a => !a.is_resolved).length;

  return (
    <div>
      {/* Header */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '2rem' }}>
        <div>
          <h1 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            <span style={{ color: '#ef4444' }}>🚨</span> SOS Alerts
            {activeCount > 0 && (
              <span style={{
                background: '#ef4444', color: 'white', borderRadius: '999px',
                padding: '0.2rem 0.7rem', fontSize: '0.85rem', fontWeight: 700
              }}>
                {activeCount} Active
              </span>
            )}
          </h1>
          <p style={{ color: 'var(--text-secondary)', marginTop: '0.25rem' }}>
            Driver & Passenger SOS emergency alerts — real-time
          </p>
        </div>
        <button className="btn btn-secondary" onClick={fetchAlerts} style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <RefreshCw size={16} /> Refresh
        </button>
      </div>

      {/* Filter Tabs */}
      <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '1.5rem' }}>
        {['all', 'active', 'resolved'].map(f => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            style={{
              padding: '0.5rem 1.25rem',
              borderRadius: '999px',
              border: 'none',
              cursor: 'pointer',
              fontWeight: 600,
              background: filter === f ? 'var(--accent-gradient)' : 'var(--bg-card)',
              color: filter === f ? 'white' : 'var(--text-secondary)',
              textTransform: 'capitalize'
            }}
          >
            {f} {f === 'all' ? `(${alerts.length})` : f === 'active' ? `(${alerts.filter(a => !a.is_resolved).length})` : `(${alerts.filter(a => a.is_resolved).length})`}
          </button>
        ))}
      </div>

      {/* Alerts List */}
      {loading ? (
        <div style={{ textAlign: 'center', padding: '3rem', color: 'var(--text-secondary)' }}>
          Loading alerts...
        </div>
      ) : filtered.length === 0 ? (
        <div className="card" style={{ textAlign: 'center', padding: '3rem' }}>
          <CheckCircle size={48} color="#10b981" style={{ marginBottom: '1rem' }} />
          <h3>No {filter !== 'all' ? filter : ''} SOS alerts</h3>
          <p style={{ color: 'var(--text-secondary)' }}>All clear! No emergencies.</p>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          {filtered.map(alert => (
            <div
              key={alert.id}
              className="card"
              style={{
                borderLeft: `4px solid ${alert.is_resolved ? '#10b981' : '#ef4444'}`,
                background: alert.is_resolved ? 'var(--bg-card)' : 'rgba(239,68,68,0.05)'
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem' }}>
                
                {/* Left - Details */}
                <div style={{ flex: 1, minWidth: '280px' }}>
                  {/* Status badge + time */}
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginBottom: '1rem' }}>
                    <span style={{
                      padding: '0.25rem 0.75rem', borderRadius: '999px', fontSize: '0.8rem', fontWeight: 700,
                      background: alert.is_resolved ? 'rgba(16,185,129,0.15)' : 'rgba(239,68,68,0.15)',
                      color: alert.is_resolved ? '#10b981' : '#ef4444'
                    }}>
                      {alert.is_resolved ? '✅ Resolved' : '🚨 ACTIVE'}
                    </span>
                    <span style={{ color: 'var(--text-secondary)', fontSize: '0.8rem', display: 'flex', alignItems: 'center', gap: '0.3rem' }}>
                      <Clock size={13} /> {new Date(alert.created_at).toLocaleString()}
                    </span>
                    <span style={{ color: 'var(--text-secondary)', fontSize: '0.8rem' }}>
                      Ride #{alert.ride_id}
                    </span>
                    {alert.triggered_by && (
                      <span style={{ 
                        color: '#ef4444', 
                        fontSize: '0.75rem', 
                        fontWeight: 'bold', 
                        border: '1px solid #ef4444', 
                        padding: '0.1rem 0.4rem', 
                        borderRadius: '4px',
                        textTransform: 'uppercase'
                      }}>
                        By: {alert.triggered_by}
                      </span>
                    )}
                  </div>

                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
                    {/* Driver Info */}
                    <div style={{ background: 'var(--bg-secondary)', padding: '1rem', borderRadius: 'var(--radius-md)' }}>
                      <p style={{ color: 'var(--text-secondary)', fontSize: '0.75rem', marginBottom: '0.5rem', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                        Driver
                      </p>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.4rem' }}>
                        <User size={15} color="var(--accent)" />
                        <span style={{ fontWeight: 600 }}>{alert.driver_name || 'Unknown'}</span>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.4rem' }}>
                        <Phone size={15} color="#10b981" />
                        <a href={`tel:${alert.driver_phone}`} style={{ color: '#10b981' }}>{alert.driver_phone || 'N/A'}</a>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                        <Car size={15} color="var(--text-secondary)" />
                        <span style={{ color: 'var(--text-secondary)' }}>{alert.vehicle_plate || 'N/A'}</span>
                      </div>
                    </div>

                    {/* Passenger Info */}
                    <div style={{ background: 'var(--bg-secondary)', padding: '1rem', borderRadius: 'var(--radius-md)' }}>
                      <p style={{ color: 'var(--text-secondary)', fontSize: '0.75rem', marginBottom: '0.5rem', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                        Passenger
                      </p>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.4rem' }}>
                        <User size={15} color="var(--accent)" />
                        <span style={{ fontWeight: 600 }}>{alert.passenger_name || 'Unknown'}</span>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                        <Phone size={15} color="#10b981" />
                        <a href={`tel:${alert.passenger_phone}`} style={{ color: '#10b981' }}>{alert.passenger_phone || 'N/A'}</a>
                      </div>
                    </div>
                  </div>
                </div>

                {/* Right - Actions */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem', minWidth: '160px' }}>
                  {alert.maps_url && (
                    <a
                      href={alert.maps_url}
                      target="_blank"
                      rel="noreferrer"
                      className="btn btn-secondary"
                      style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', justifyContent: 'center', textDecoration: 'none' }}
                    >
                      <MapPin size={16} /> View Location
                    </a>
                  )}
                  {!alert.is_resolved && (
                    <button
                      className="btn"
                      onClick={() => resolveAlert(alert.id)}
                      style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', justifyContent: 'center', background: '#10b981', color: 'white', border: 'none' }}
                    >
                      <CheckCircle size={16} /> Mark Resolved
                    </button>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
