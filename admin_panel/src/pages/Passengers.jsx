import { useState, useEffect } from 'react';
import api, { resolveAssetUrl } from '../api';
import { Search, User, MapPin } from 'lucide-react';

export default function Passengers() {
  const [passengers, setPassengers] = useState([]);
  const [searchPhone, setSearchPhone] = useState('');
  const [searchResult, setSearchResult] = useState(null);
  const [loading, setLoading] = useState(true);
  const [searchLoading, setSearchLoading] = useState(false);

  useEffect(() => {
    const fetchPassengers = async () => {
      try {
        const res = await api.get('/admin/passengers');
        setPassengers(res.data.passengers);
      } catch (err) {
        console.error(err);
      } finally {
        setLoading(false);
      }
    };
    fetchPassengers();
  }, []);

  const handleSearch = async (e) => {
    e.preventDefault();
    if (!searchPhone) return;
    setSearchLoading(true);
    try {
      const res = await api.get(`/admin/passengers/${searchPhone}`);
      setSearchResult(res.data);
    } catch (err) {
      console.error(err);
      alert('Passenger not found');
      setSearchResult(null);
    } finally {
      setSearchLoading(false);
    }
  };

  const handleSuspend = async (id, isSuspended) => {
    try {
      await api.post(`/admin/passengers/${id}/status`);
      alert(`Passenger ${isSuspended ? 'unsuspended' : 'suspended'} successfully`);
      fetchPassengers();
    } catch (e) {
      alert("Error updating passenger status");
    }
  };

  const viewHistory = async (id) => {
    setSearchPhone(id);
    setSearchLoading(true);
    try {
      const res = await api.get(`/admin/passengers/${id}`);
      setSearchResult(res.data);
      // Scroll to top
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (err) {
      alert('Passenger not found');
    } finally {
      setSearchLoading(false);
    }
  };

  return (
    <div>
      <h2 style={{ marginBottom: '2rem' }}>Passenger Management</h2>

      <div className="glass-card" style={{ marginBottom: '2rem' }}>
        <h3 style={{ marginBottom: '1rem' }}>Search Passenger</h3>
        <form onSubmit={handleSearch} style={{ display: 'flex', gap: '1rem' }}>
          <input 
            type="text" 
            className="input-field" 
            placeholder="Enter Name, Phone or Telegram ID..." 
            value={searchPhone}
            onChange={(e) => setSearchPhone(e.target.value)}
            style={{ maxWidth: '400px' }}
          />
          <button type="submit" className="btn btn-primary" disabled={searchLoading}>
            <Search size={18} /> {searchLoading ? 'Searching...' : 'Search'}
          </button>
        </form>

        {searchResult && (
          <div style={{ marginTop: '2rem', padding: '1.5rem', background: 'rgba(255,255,255,0.03)', borderRadius: 'var(--radius-md)' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '1.5rem', marginBottom: '2rem' }}>
              <div style={{ width: '80px', height: '80px', borderRadius: '50%', overflow: 'hidden', background: 'var(--bg-tertiary)', border: '2px solid var(--border-color)' }}>
                {searchResult.passenger.profile_pic_url ? (
                  <img src={resolveAssetUrl(searchResult.passenger.profile_pic_url)} alt="Profile" style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
                ) : (
                  <div style={{ width: '100%', height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-secondary)' }}>
                    <User size={40} />
                  </div>
                )}
              </div>
              <div style={{ flex: 1 }}>
                <h3 className="text-gradient" style={{ fontSize: '1.5rem', marginBottom: '0.25rem' }}>{searchResult.passenger.name}</h3>
                <p style={{ color: 'var(--text-secondary)', marginBottom: '0.25rem' }}>Phone: {searchResult.passenger.phone}</p>
                <p style={{ color: 'var(--text-secondary)', marginBottom: '0.25rem' }}>Language: {searchResult.passenger.language?.toUpperCase()}</p>
                <p style={{ color: 'var(--text-secondary)' }}>⭐ {searchResult.passenger.rating || '5.0'} Rating</p>
              </div>
              <div style={{ textAlign: 'right' }}>
                <span className={`badge ${searchResult.passenger.account_status === 'ACTIVE' ? 'badge-approved' : 'badge-danger'}`} style={{ marginBottom: '1rem', display: 'inline-block' }}>
                  {searchResult.passenger.account_status || 'ACTIVE'}
                </span>
                <br />
                <button 
                  className={searchResult.passenger.account_status === 'SUSPENDED' ? "btn btn-success" : "btn btn-danger"} 
                  onClick={() => handleSuspend(searchResult.passenger.id, searchResult.passenger.account_status === 'SUSPENDED')}
                >
                  {searchResult.passenger.account_status === 'SUSPENDED' ? 'Unsuspend' : 'Suspend / Block'}
                </button>
              </div>
            </div>

            <h4 style={{ marginBottom: '1rem', borderBottom: '1px solid var(--border-color)', paddingBottom: '0.5rem' }}>Ride History</h4>
            {searchResult.ride_history.length > 0 ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                {searchResult.ride_history.map(ride => (
                  <div key={ride.id} style={{ padding: '1rem', background: 'var(--bg-tertiary)', borderRadius: 'var(--radius-md)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <div>
                      <p style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.25rem', fontSize: '0.9rem' }}>
                        <MapPin size={14} color="var(--accent-primary)" /> {ride.pickup_name}
                      </p>
                      <p style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.5rem', fontSize: '0.9rem' }}>
                        <MapPin size={14} color="var(--danger)" /> {ride.dropoff_name}
                      </p>
                      <span className={`badge ${ride.status === 'COMPLETED' ? 'badge-approved' : 'badge-pending'}`}>
                        {ride.status}
                      </span>
                    </div>
                    <div style={{ textAlign: 'right' }}>
                      <p style={{ color: 'var(--text-secondary)', fontSize: '0.8rem', marginBottom: '0.25rem' }}>Date: {new Date(ride.created_at).toLocaleDateString()}</p>
                      <p style={{ fontSize: '1.1rem', fontWeight: '600' }}>Rs. {ride.fare}</p>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p style={{ color: 'var(--text-secondary)' }}>No rides found for this passenger.</p>
            )}
          </div>
        )}
      </div>

      <div className="glass-card">
        <h3 style={{ marginBottom: '1.5rem' }}>All Passengers</h3>
        {loading ? (
          <p>Loading passengers...</p>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>ID / Telegram</th>
                  <th>Name</th>
                  <th>Phone</th>
                  <th>Rating</th>
                  <th>Total Rides</th>
                  <th>Joined Date</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {passengers.map(pass => (
                  <tr key={pass.id}>
                    <td style={{ fontWeight: '500' }}>{pass.id}</td>
                    <td>{pass.name}</td>
                    <td>{pass.phone || 'N/A'}</td>
                    <td>⭐ {pass.rating || '5.0'}</td>
                    <td>{pass.total_rides || 0}</td>
                    <td>{pass.created_at ? new Date(pass.created_at).toLocaleDateString() : 'N/A'}</td>
                    <td>
                      <span className={`badge ${pass.account_status === 'ACTIVE' ? 'badge-approved' : 'badge-danger'}`}>
                        {pass.account_status || 'ACTIVE'}
                      </span>
                    </td>
                    <td>
                      <div style={{ display: 'flex', gap: '0.5rem' }}>
                        <button className="btn btn-secondary" style={{ padding: '0.4rem 0.8rem', fontSize: '0.8rem' }} onClick={() => viewHistory(pass.id)}>
                          View History
                        </button>
                        <button 
                          className={pass.account_status === 'SUSPENDED' ? "btn btn-success" : "btn btn-danger"} 
                          style={{ padding: '0.4rem 0.8rem', fontSize: '0.8rem' }}
                          onClick={() => handleSuspend(pass.id, pass.account_status === 'SUSPENDED')}
                        >
                          {pass.account_status === 'SUSPENDED' ? 'Unsuspend' : 'Suspend'}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {passengers.length === 0 && (
                  <tr>
                    <td colSpan="8" style={{ textAlign: 'center', color: 'var(--text-secondary)', padding: '2rem' }}>
                      No passengers found in the system.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
