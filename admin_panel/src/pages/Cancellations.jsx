import React, { useState, useEffect } from 'react';
import api from '../api';
import { XCircle, User, Car } from 'lucide-react';

export default function Cancellations() {
  const [feedback, setFeedback] = useState([]);
  const [loading, setLoading] = useState(true);

  const fetchFeedback = () => {
    api.get('/admin/cancellation_feedback')
      .then(res => {
        if (res.data.status === 'success') {
          setFeedback(res.data.data);
        }
        setLoading(false);
      })
      .catch(err => {
        console.error(err);
        setLoading(false);
      });
  };

  useEffect(() => {
    fetchFeedback();
    const interval = setInterval(fetchFeedback, 15000);
    return () => clearInterval(interval);
  }, []);

  if (loading && feedback.length === 0) return <div style={{ padding: '2rem' }}>Loading Feedback...</div>;

  return (
    <div>
      <h2 style={{ marginBottom: '1.5rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
        <XCircle size={28} color="#ef4444" /> Cancellation Feedback
      </h2>

      {feedback.length === 0 ? (
        <div className="card" style={{ textAlign: 'center', padding: '3rem', color: 'var(--text-secondary)' }}>
          No cancellation feedback available.
        </div>
      ) : (
        <div style={{ display: 'grid', gap: '1rem', gridTemplateColumns: 'repeat(auto-fill, minmax(350px, 1fr))' }}>
          {feedback.map(f => (
            <div key={f.ride_id} className="card" style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>Ride #{f.ride_id}</span>
                <span className="badge" style={{ 
                  background: f.cancelled_by === 'passenger' ? 'rgba(59, 130, 246, 0.2)' : 'rgba(239, 68, 68, 0.2)',
                  color: f.cancelled_by === 'passenger' ? '#60A5FA' : '#F87171' 
                }}>
                  By {f.cancelled_by}
                </span>
              </div>
              
              <div style={{ padding: '1rem', background: 'rgba(255,255,255,0.03)', borderRadius: 'var(--radius-sm)', borderLeft: '3px solid #ef4444' }}>
                <h4 style={{ margin: '0 0 0.5rem 0', color: 'white' }}>"{f.cancel_reason}"</h4>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.25rem', fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
                  <span style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}><User size={14} /> Passenger: {f.passenger_name}</span>
                  {f.driver_name !== 'N/A' && (
                    <span style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}><Car size={14} /> Driver: {f.driver_name}</span>
                  )}
                </div>
              </div>
              
              <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', display: 'flex', justifyContent: 'space-between' }}>
                <span>From: {f.pickup}</span>
                <span>{f.created_at}</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
