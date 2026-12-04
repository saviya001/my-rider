import { useState, useEffect } from 'react';
import { Routes, Route, Link, useLocation, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  Users,
  UserCircle,
  Map,
  Tag,
  AlertTriangle,
  Settings,
  Navigation,
  CheckCircle,
  Siren,
  XCircle,
  Lock,
  LogOut,
} from 'lucide-react';
import api, { getAdminToken, setAdminToken, clearAdminToken } from './api';
import Dashboard from './pages/Dashboard';
import Drivers from './pages/Drivers';
import Passengers from './pages/Passengers';
import LiveMap from './pages/LiveMap';
import Promos from './pages/Promos';
import SettingsPage from './pages/Settings';
import Rides from './pages/Rides';
import Payments from './pages/Payments';
import SosAlerts from './pages/SosAlerts';
import Cancellations from './pages/Cancellations';

function AdminLoginScreen({ onAuthenticated }) {
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const res = await api.post('/admin/login', { password });
      if (res.data?.access_token) {
        setAdminToken(res.data.access_token);
        onAuthenticated();
      }
    } catch (err) {
      setError(err?.response?.data?.detail || 'Invalid admin password or server unreachable.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1.5rem' }}>
      <div className="glass-card" style={{ width: '100%', maxWidth: '420px', padding: '2.5rem' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginBottom: '0.5rem' }}>
          <Lock size={26} color="var(--accent-primary)" />
          <h2 className="text-gradient" style={{ margin: 0 }}>My Rider Admin</h2>
        </div>
        <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem', marginBottom: '1.75rem' }}>
          Sign in with your administrator password to access the portal.
        </p>

        {error && (
          <div style={{ marginBottom: '1rem', padding: '0.75rem 1rem', borderRadius: 'var(--radius-md)', background: 'rgba(239,68,68,0.12)', border: '1px solid #ef4444', color: '#ef4444', fontSize: '0.85rem' }}>
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          <input
            type="password"
            className="input-field"
            placeholder="Admin Password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            autoFocus
            style={{ width: '100%' }}
          />
          <button type="submit" className="btn btn-primary" disabled={submitting} style={{ width: '100%', justifyContent: 'center' }}>
            {submitting ? 'Signing in...' : 'Sign In'}
          </button>
        </form>
      </div>
    </div>
  );
}

function App() {
  const location = useLocation();
  const navigate = useNavigate();
  const [isAuthenticated, setIsAuthenticated] = useState(() => Boolean(getAdminToken()));

  useEffect(() => {
    const handleUnauthorized = () => setIsAuthenticated(false);
    window.addEventListener('admin-unauthorized', handleUnauthorized);
    return () => window.removeEventListener('admin-unauthorized', handleUnauthorized);
  }, []);

  if (!isAuthenticated) {
    return <AdminLoginScreen onAuthenticated={() => setIsAuthenticated(true)} />;
  }

  const handleLogout = () => {
    clearAdminToken();
    setIsAuthenticated(false);
  };

  const navItems = [
    { path: '/', label: 'Dashboard', icon: <LayoutDashboard size={20} /> },
    { path: '/map', label: 'Live Map / God View', icon: <Map size={20} /> },
    { path: '/rides', label: 'Active Rides', icon: <Navigation size={20} /> },
    { path: '/drivers', label: 'Drivers', icon: <Users size={20} /> },
    { path: '/passengers', label: 'Passengers', icon: <UserCircle size={20} /> },
    { path: '/payments', label: 'Payments', icon: <AlertTriangle size={20} /> },
    { path: '/promos', label: 'Promos', icon: <Tag size={20} /> },
    { path: '/sos', label: '🚨 SOS Alerts', icon: <Siren size={20} color="#ef4444" /> },
    { path: '/cancellations', label: 'Cancellations', icon: <XCircle size={20} color="#ef4444" /> },
  ];

  return (
    <div className="app-container">
      <aside className="sidebar">
        <div style={{ padding: '2rem', borderBottom: '1px solid var(--border-color)' }}>
          <h2 className="text-gradient">My Rider Admin</h2>
          <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem' }}>Ride-Sharing Portal</p>
        </div>

        <nav style={{ flex: 1, padding: '1.5rem 1rem', display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
          {navItems.map((item) => (
            <Link
              key={item.path}
              to={item.path}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '1rem',
                padding: '0.75rem 1rem',
                borderRadius: 'var(--radius-md)',
                color: location.pathname === item.path ? 'white' : 'var(--text-secondary)',
                background: location.pathname === item.path ? 'var(--accent-gradient)' : 'transparent',
                textDecoration: 'none',
                fontWeight: location.pathname === item.path ? '600' : '500',
                transition: 'var(--transition)',
              }}
            >
              {item.icon}
              {item.label}
            </Link>
          ))}
        </nav>

        <div style={{ padding: '1.5rem 1rem', borderTop: '1px solid var(--border-color)', display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
          <button
            className="btn btn-secondary"
            style={{
              width: '100%',
              background: location.pathname === '/settings' ? 'var(--accent-gradient)' : '',
              color: location.pathname === '/settings' ? 'white' : '',
            }}
            onClick={() => navigate('/settings')}
          >
            <Settings size={20} /> Settings
          </button>
          <button className="btn btn-secondary" style={{ width: '100%' }} onClick={handleLogout}>
            <LogOut size={18} /> Sign Out
          </button>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
            <div
              style={{
                width: '40px',
                height: '40px',
                borderRadius: '50%',
                background: 'rgba(16, 185, 129, 0.1)',
                color: 'var(--success)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              <CheckCircle size={20} />
            </div>
            <div>
              <h4 style={{ margin: 0 }}>System Status</h4>
              <p style={{ margin: 0, fontSize: '0.8rem', color: 'var(--success)' }}>All systems operational</p>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
            <span style={{ fontWeight: '500' }}>Admin User</span>
            <img
              src="https://ui-avatars.com/api/?name=Admin&background=3B82F6&color=fff"
              alt="Admin"
              style={{ width: '40px', height: '40px', borderRadius: '50%' }}
            />
          </div>
        </header>

        <div className="page-content">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/map" element={<LiveMap />} />
            <Route path="/rides" element={<Rides />} />
            <Route path="/drivers" element={<Drivers />} />
            <Route path="/passengers" element={<Passengers />} />
            <Route path="/payments" element={<Payments />} />
            <Route path="/promos" element={<Promos />} />
            <Route path="/sos" element={<SosAlerts />} />
            <Route path="/cancellations" element={<Cancellations />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Routes>
        </div>
      </main>
    </div>
  );
}

export default App;
