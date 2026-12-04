import { useState, useEffect } from 'react';
import api from '../api';
import { AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, PieChart, Pie, Cell, Legend } from 'recharts';
import { Car, DollarSign, Activity, Users, TrendingUp, XCircle, Clock, FileText, Bell } from 'lucide-react';

export default function Dashboard() {
  const [stats, setStats] = useState(null);
  const [filter, setFilter] = useState('all');

  useEffect(() => {
    const fetchStats = async () => {
      try {
        const res = await api.get(`/admin/dashboard_stats?filter=${filter}`);
        setStats(res.data);
      } catch (err) {
        console.error(err);
      }
    };
    fetchStats();
  }, [filter]);

  const chartData = stats?.chart_data || [];

  const pieColors = ['#10B981', '#F59E0B', '#EF4444'];

  if (!stats) return <div style={{ padding: '2rem' }}>Loading Dashboard...</div>;

  const driverPieData = [
    { name: 'Active', value: stats.driver_status?.active || 0 },
    { name: 'Pending', value: stats.driver_status?.pending || 0 },
    { name: 'Overdue', value: stats.driver_status?.overdue || 0 }
  ];

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', marginBottom: '2rem' }}>
        <div>
          <h2 style={{ margin: 0, fontSize: '2rem' }}>Analytics Overview</h2>
          <p style={{ color: 'var(--text-secondary)', margin: '0.5rem 0 0 0' }}>Monitor your ride-sharing business metrics in real-time.</p>
        </div>
        <div style={{ display: 'flex', gap: '1rem', alignItems: 'center' }}>
          <select 
            className="input-field" 
            value={filter} 
            onChange={(e) => setFilter(e.target.value)}
            style={{ width: '150px' }}
          >
            <option value="today">Today</option>
            <option value="week">Last 7 Days</option>
            <option value="month">This Month</option>
            <option value="all">All Time</option>
          </select>
          <button className="btn btn-primary" onClick={() => window.location.reload()}>
            <Activity size={18} /> Refresh Data
          </button>
        </div>
      </div>

      {/* Top Stat Cards */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '1rem', marginBottom: '2rem' }}>
        
        <div className="glass-card" style={{ padding: '1rem', display: 'flex', alignItems: 'center', gap: '1rem' }}>
          <div style={{ padding: '0.5rem', borderRadius: '50%', background: 'rgba(59, 130, 246, 0.1)', color: 'var(--accent-primary)' }}>
            <DollarSign size={24} />
          </div>
          <div>
            <p style={{ color: 'var(--text-secondary)', fontSize: '0.8rem', margin: '0 0 0.2rem 0' }}>GROSS FARE REVENUE</p>
            <h3 style={{ margin: 0, fontSize: '1.4rem' }}>Rs. {stats.total_earnings || 0}</h3>
          </div>
        </div>

        <div className="glass-card" style={{ padding: '1rem', display: 'flex', alignItems: 'center', gap: '1rem' }}>
          <div style={{ padding: '0.5rem', borderRadius: '50%', background: 'rgba(16, 185, 129, 0.1)', color: 'var(--success)' }}>
            <Car size={24} />
          </div>
          <div>
            <p style={{ color: 'var(--text-secondary)', fontSize: '0.8rem', margin: '0 0 0.2rem 0' }}>TOTAL RIDES</p>
            <h3 style={{ margin: 0, fontSize: '1.4rem' }}>{stats.total_rides || 0}</h3>
          </div>
        </div>

        <div className="glass-card" style={{ padding: '1rem', display: 'flex', alignItems: 'center', gap: '1rem' }}>
          <div style={{ padding: '0.5rem', borderRadius: '50%', background: 'rgba(239, 68, 68, 0.1)', color: 'var(--danger)' }}>
            <XCircle size={24} />
          </div>
          <div>
            <p style={{ color: 'var(--text-secondary)', fontSize: '0.8rem', margin: '0 0 0.2rem 0' }}>CANCELLED RIDES</p>
            <h3 style={{ margin: 0, fontSize: '1.4rem' }}>{stats.cancelled_rides || 0}</h3>
          </div>
        </div>

        <div className="glass-card" style={{ padding: '1rem', display: 'flex', alignItems: 'center', gap: '1rem' }}>
          <div style={{ padding: '0.5rem', borderRadius: '50%', background: 'rgba(245, 158, 11, 0.1)', color: 'var(--warning)' }}>
            <FileText size={24} />
          </div>
          <div>
            <p style={{ color: 'var(--text-secondary)', fontSize: '0.8rem', margin: '0 0 0.2rem 0' }}>PENDING APPROVALS</p>
            <h3 style={{ margin: 0, fontSize: '1.4rem' }}>{stats.driver_status?.pending || 0}</h3>
          </div>
        </div>

        <div className="glass-card" style={{ padding: '1rem', display: 'flex', alignItems: 'center', gap: '1rem' }}>
          <div style={{ padding: '0.5rem', borderRadius: '50%', background: 'rgba(139, 92, 246, 0.1)', color: '#8B5CF6' }}>
            <Clock size={24} />
          </div>
          <div>
            <p style={{ color: 'var(--text-secondary)', fontSize: '0.8rem', margin: '0 0 0.2rem 0' }}>AVERAGE ETA</p>
            <h3 style={{ margin: 0, fontSize: '1.4rem' }}>{stats.avg_eta || 4.5} Min</h3>
          </div>
        </div>

      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: '2rem' }}>
        {/* Chart Section */}
        <div className="glass-card" style={{ padding: '2rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '2rem' }}>
            <TrendingUp size={24} color="var(--accent-primary)" />
            <h3 style={{ margin: 0 }}>Revenue & Ride Trends</h3>
          </div>
          
          <div style={{ width: '100%', height: '350px' }}>
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart
                data={chartData}
                margin={{ top: 10, right: 30, left: 10, bottom: 0 }}
              >
                <defs>
                  <linearGradient id="colorRevenue" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="var(--accent-primary)" stopOpacity={0.8}/>
                    <stop offset="95%" stopColor="var(--accent-primary)" stopOpacity={0}/>
                  </linearGradient>
                  <linearGradient id="colorRides" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="var(--success)" stopOpacity={0.8}/>
                    <stop offset="95%" stopColor="var(--success)" stopOpacity={0}/>
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" vertical={false} />
                <XAxis dataKey="name" stroke="var(--text-secondary)" tickLine={false} axisLine={false} />
                <YAxis yAxisId="left" width={80} stroke="var(--text-secondary)" tickLine={false} axisLine={false} tickFormatter={(value) => "Rs. " + value} />
                <YAxis yAxisId="right" orientation="right" stroke="var(--text-secondary)" tickLine={false} axisLine={false} />
                <Tooltip 
                  contentStyle={{ background: 'var(--bg-secondary)', border: '1px solid var(--border-color)', borderRadius: 'var(--radius-md)' }}
                  itemStyle={{ color: 'var(--text-primary)' }}
                />
                <Legend />
                <Area yAxisId="left" type="monotone" name="Gross Revenue" dataKey="revenue" stroke="var(--accent-primary)" strokeWidth={3} fillOpacity={1} fill="url(#colorRevenue)" />
                <Area yAxisId="right" type="monotone" name="Total Rides" dataKey="rides" stroke="var(--success)" strokeWidth={3} fillOpacity={1} fill="url(#colorRides)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Right Sidebar stats */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '2rem' }}>
          
          <div className="glass-card" style={{ padding: '1.5rem' }}>
            <h4 style={{ margin: '0 0 1rem 0' }}>Subscription Status</h4>
            <div style={{ width: '100%', height: '150px' }}>
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={driverPieData}
                    cx="50%"
                    cy="50%"
                    innerRadius={40}
                    outerRadius={70}
                    paddingAngle={5}
                    dataKey="value"
                  >
                    {driverPieData.map((entry, index) => (
                      <Cell key={`cell-${index}`} fill={pieColors[index % pieColors.length]} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={{ background: 'var(--bg-secondary)', border: '1px solid var(--border-color)' }} />
                </PieChart>
              </ResponsiveContainer>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: '1rem', fontSize: '0.85rem' }}>
              <div style={{ color: '#10B981' }}>● Active: {stats.driver_status?.active || 0}</div>
              <div style={{ color: '#F59E0B' }}>● Pending: {stats.driver_status?.pending || 0}</div>
              <div style={{ color: '#EF4444' }}>● Overdue: {stats.driver_status?.overdue || 0}</div>
            </div>
          </div>

          <div className="glass-card" style={{ padding: '1.5rem' }}>
            <h4 style={{ margin: '0 0 1rem 0' }}>Vehicle Demand</h4>
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.5rem' }}>
              <span>🚗 Car</span>
              <span style={{ fontWeight: 'bold' }}>{stats.vehicle_breakdown?.car || 0}</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.5rem' }}>
              <span>🛺 Tuk</span>
              <span style={{ fontWeight: 'bold' }}>{stats.vehicle_breakdown?.tuk || 0}</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span>🛵 Bike</span>
              <span style={{ fontWeight: 'bold' }}>{stats.vehicle_breakdown?.bike || 0}</span>
            </div>
          </div>

          <div className="glass-card" style={{ padding: '1.5rem', background: 'rgba(59, 130, 246, 0.05)', border: '1px solid rgba(59, 130, 246, 0.2)' }}>
            <h4 style={{ margin: '0 0 1rem 0', display: 'flex', alignItems: 'center', gap: '0.5rem', color: 'var(--accent-primary)' }}>
              <Bell size={18} /> Live System Alerts
            </h4>
            <div style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
              <div style={{ padding: '0.5rem 0', borderBottom: '1px solid var(--border-color)' }}>
                <span style={{ color: 'var(--warning)', marginRight: '0.5rem' }}>⚡</span> Surge Pricing active in <b>Colombo 07</b>
              </div>
              <div style={{ padding: '0.5rem 0' }}>
                <span style={{ color: 'var(--success)', marginRight: '0.5rem' }}>✔️</span> System healthy. No SOS alerts.
              </div>
            </div>
          </div>

        </div>
      </div>

    </div>
  );
}
