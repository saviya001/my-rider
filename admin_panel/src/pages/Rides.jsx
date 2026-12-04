import { useState, useEffect } from 'react';
import api from '../api';
import { Map, XCircle, AlertTriangle } from 'lucide-react';

export default function Rides() {
  const [rides, setRides] = useState([]);
  const [loading, setLoading] = useState(true);

  const fetchRides = async () => {
    try {
      const res = await api.get('/admin/active_rides');
      setRides(res.data.rides);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchRides();
    const interval = setInterval(fetchRides, 5000);
    return () => clearInterval(interval);
  }, []);

  const handleCancel = async (id) => {
    if (window.confirm("Are you sure you want to FORCE CANCEL this ride?")) {
      try {
        await api.post(`/admin/rides/${id}/cancel`);
        alert("Ride cancelled successfully.");
        fetchRides();
      } catch (err) {
        alert("Failed to cancel ride.");
      }
    }
  };

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '2rem' }}>
        <div>
          <h2 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <Map size={28} color="var(--accent-primary)" /> Active Rides
          </h2>
          <p style={{ color: 'var(--text-secondary)', margin: '0.5rem 0 0 0' }}>Monitor and manage ongoing rides.</p>
        </div>
      </div>

      <div className="glass-card" style={{ padding: '0' }}>
        {loading ? (
          <p style={{ padding: '2rem', textAlign: 'center' }}>Loading rides...</p>
        ) : rides.length === 0 ? (
          <p style={{ padding: '2rem', textAlign: 'center', color: 'var(--text-secondary)' }}>No active rides found.</p>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse' }}>
            <thead>
              <tr style={{ borderBottom: '1px solid rgba(255,255,255,0.1)', textAlign: 'left' }}>
                <th style={{ padding: '1rem' }}>ID</th>
                <th style={{ padding: '1rem' }}>Passenger</th>
                <th style={{ padding: '1rem' }}>Driver</th>
                <th style={{ padding: '1rem' }}>Route</th>
                <th style={{ padding: '1rem' }}>Status</th>
                <th style={{ padding: '1rem' }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {rides.map(r => (
                <tr key={r.id} style={{ borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
                  <td style={{ padding: '1rem' }}>#{r.id}</td>
                  <td style={{ padding: '1rem' }}>
                    {r.passenger_name} <br />
                    <small style={{ color: 'var(--text-secondary)' }}>{r.passenger_phone}</small>
                  </td>
                  <td style={{ padding: '1rem' }}>
                    {r.driver_name} <br />
                    <small style={{ color: 'var(--text-secondary)' }}>{r.driver_phone}</small>
                  </td>
                  <td style={{ padding: '1rem' }}>
                    <div style={{ fontSize: '0.85rem' }}>
                      <span style={{ color: 'var(--success)' }}>Pickup:</span> {r.pickup_name} <br />
                      <span style={{ color: 'var(--error)' }}>Dropoff:</span> {r.dropoff_name}
                    </div>
                  </td>
                  <td style={{ padding: '1rem' }}>
                    <span className={`badge ${r.status === 'ON_TRIP' ? 'badge-primary' : 'badge-warning'}`}>
                      {r.status}
                    </span>
                  </td>
                  <td style={{ padding: '1rem' }}>
                    <button 
                      onClick={() => handleCancel(r.id)}
                      className="btn btn-outline" 
                      style={{ color: 'var(--error)', borderColor: 'var(--error)', padding: '0.25rem 0.75rem', fontSize: '0.85rem' }}
                    >
                      <XCircle size={16} style={{ marginRight: '0.25rem' }} /> Cancel
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
