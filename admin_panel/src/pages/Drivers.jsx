import { useState, useEffect } from 'react';
import api, { resolveAssetUrl } from '../api';
import { Search, CheckCircle, XCircle, Info, Star, FileText, Ban, User, Activity, AlertTriangle, Clock, MessageSquare } from 'lucide-react';

export default function Drivers() {
  const [drivers, setDrivers] = useState([]);
  const [searchId, setSearchId] = useState('');
  const [searchResult, setSearchResult] = useState(null);
  const [loading, setLoading] = useState(true);
  const [searchLoading, setSearchLoading] = useState(false);
  const [vehicleFilter, setVehicleFilter] = useState('All');
  const [tableSearch, setTableSearch] = useState('');
  const [currentPage, setCurrentPage] = useState(1);
  const itemsPerPage = 10;

  // Modals state
  const [showDocsModal, setShowDocsModal] = useState(false);
  const [showFeedbackModal, setShowFeedbackModal] = useState(false);
  const [showHistoryModal, setShowHistoryModal] = useState(false);
  const [showEditModal, setShowEditModal] = useState(false);
  const [editTab, setEditTab] = useState('notes');
  const [adminNotes, setAdminNotes] = useState('');
  const [selectedDriver, setSelectedDriver] = useState(null);
  
  // Data states
  const [feedbacks, setFeedbacks] = useState([]);
  const [tripHistory, setTripHistory] = useState([]);

  const fetchDrivers = async () => {
    try {
      const res = await api.get('/admin/drivers');
      setDrivers(res.data.drivers);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchDrivers();
  }, []);

  const handleApprove = async (driverId) => {
    try {
      await api.post(`/admin/drivers/${driverId}/approve`);
      fetchDrivers();
    } catch (err) {
      console.error(err);
      alert('Failed to approve driver');
    }
  };

  const handleReject = async (driverId) => {
    const reason = window.prompt("Enter reason for rejection:");
    if (!reason) return;
    try {
      await api.post(`/admin/drivers/${driverId}/reject`, { reason });
      fetchDrivers();
    } catch (err) {
      console.error(err);
      alert('Failed to reject driver');
    }
  };

  const handleRequestPayment = async (driverId) => {
    try {
      await api.post(`/admin/drivers/${driverId}/request_payment`);
      alert('Payment reminder sent to driver.');
    } catch (err) {
      alert('Failed to request payment');
    }
  };

  const handleSettlePayment = async (driverId) => {
    if(!window.confirm("Confirm that this driver has settled their payment?")) return;
    try {
      await api.post(`/admin/drivers/${driverId}/settle_payment`);
      alert('Payment marked as settled.');
      if (searchResult && searchResult.driver.id === driverId) {
        setSearchResult({...searchResult, driver: {...searchResult.driver, payment_due: false}});
      }
      fetchDrivers();
    } catch (err) {
      alert('Failed to settle payment');
    }
  };

  const handleSuspend = async (driverId, isSuspended) => {
    if(window.confirm(`Are you sure you want to ${isSuspended ? 'unsuspend' : 'suspend'} this driver?`)) {
      try {
        const res = await api.post(`/admin/drivers/${driverId}/status`);
        alert(res.data.message);
        if (searchResult && searchResult.driver.id === driverId) {
           setSearchResult({...searchResult, driver: {...searchResult.driver, account_status: res.data.new_status}});
        }
        fetchDrivers();
      } catch (err) {
        alert('Failed to update status');
      }
    }
  };

  const handleSearch = async (e) => {
    e.preventDefault();
    if (!searchId) return;
    setSearchLoading(true);
    try {
      const res = await api.get(`/admin/drivers/${searchId.trim()}`);
      setSearchResult(res.data);
    } catch (err) {
      console.error(err);
      alert('Driver not found');
      setSearchResult(null);
    } finally {
      setSearchLoading(false);
    }
  };

  const openDocs = (driver) => {
    setSelectedDriver(driver);
    setShowDocsModal(true);
  };
  
  const openFeedback = async (driver) => {
    setSelectedDriver(driver);
    try {
      const res = await api.get(`/admin/drivers/${driver.id}/feedback`);
      setFeedbacks(res.data.feedbacks);
      setShowFeedbackModal(true);
    } catch (e) {
      alert("Error fetching feedback");
    }
  };

  const openHistory = async (driver) => {
    setSelectedDriver(driver);
    try {
      const res = await api.get(`/admin/drivers/${driver.id}/trip_history`);
      setTripHistory(res.data.rides);
      setShowHistoryModal(true);
    } catch (e) {
      alert("Error fetching history");
    }
  };

  const openEdit = (driver) => {
    setSelectedDriver(driver);
    setAdminNotes(driver.admin_notes || '');
    setEditTab('notes');
    setShowEditModal(true);
  };

  const handleSaveNotes = async () => {
    try {
      await api.put(`/admin/drivers/${selectedDriver.id}/notes`, { notes: adminNotes });
      alert("Admin notes updated!");
      // update local state
      if (searchResult && searchResult.driver.id === selectedDriver.id) {
        setSearchResult({...searchResult, driver: {...searchResult.driver, admin_notes: adminNotes}});
      }
      setShowEditModal(false);
      fetchDrivers();
    } catch (e) {
      alert("Error saving notes");
    }
  };

  const handleForceLogout = async () => {
    if (!window.confirm("Are you sure you want to force logout this driver?")) return;
    try {
      await api.post(`/admin/drivers/${selectedDriver.id}/force_logout`);
      alert("Driver force logged out");
    } catch (e) {
      alert("Error forcing logout");
    }
  };

  const handleResetPassword = async () => {
    if (!window.confirm("Send password reset link via Telegram/SMS?")) return;
    try {
      await api.post(`/admin/drivers/${selectedDriver.id}/reset_password`);
      alert("Reset link sent successfully");
    } catch (e) {
      alert("Error sending reset link");
    }
  };

  const renderRatingBar = (stars, count, total) => {
    const percentage = total > 0 ? (count / total) * 100 : 0;
    return (
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.25rem' }}>
        <span style={{ width: '45px', fontSize: '0.8rem', color: 'var(--text-secondary)' }}>{stars} Stars</span>
        <div style={{ flex: 1, height: '8px', background: 'var(--bg-primary)', borderRadius: '4px', overflow: 'hidden' }}>
          <div style={{ width: `${percentage}%`, height: '100%', background: 'var(--warning)' }}></div>
        </div>
        <span style={{ width: '30px', fontSize: '0.8rem', textAlign: 'right' }}>{count}</span>
      </div>
    );
  };

  const filteredDrivers = drivers.filter(d => {
    const matchesVehicle = vehicleFilter === 'All' || d.vehicle_type === vehicleFilter;
    const matchesSearch = d.name?.toLowerCase().includes(tableSearch.toLowerCase()) || d.id.toString().includes(tableSearch) || d.vehicle_plate?.toLowerCase().includes(tableSearch.toLowerCase());
    return matchesVehicle && matchesSearch;
  });

  const totalPages = Math.ceil(filteredDrivers.length / itemsPerPage);
  const paginatedDrivers = filteredDrivers.slice((currentPage - 1) * itemsPerPage, currentPage * itemsPerPage);

  return (
    <div>
      <h2 style={{ marginBottom: '2rem' }}>Driver Management</h2>

      <div className="glass-card" style={{ marginBottom: '2rem' }}>
        <h3 style={{ marginBottom: '1rem' }}>Search Advanced Profile</h3>
        <form onSubmit={handleSearch} style={{ display: 'flex', gap: '1rem' }}>
          <input 
            type="text" 
            className="input-field" 
            placeholder="Enter Driver ID (e.g. 10000001)" 
            value={searchId}
            onChange={(e) => setSearchId(e.target.value)}
            style={{ maxWidth: '400px' }}
          />
          <button type="submit" className="btn btn-primary" disabled={searchLoading}>
            <Search size={18} /> {searchLoading ? 'Searching...' : 'Search'}
          </button>
        </form>

        {searchResult && (
          <div style={{ marginTop: '2rem', display: 'flex', gap: '2rem', flexWrap: 'wrap' }}>
            
            {/* Left Column: Basic Info & Ratings */}
            <div style={{ flex: '1 1 300px', background: 'var(--bg-tertiary)', padding: '1.5rem', borderRadius: 'var(--radius-md)' }}>
              <div style={{ display: 'flex', gap: '1.5rem', alignItems: 'center', marginBottom: '1.5rem' }}>
                <div style={{ width: '100px', height: '100px', borderRadius: '50%', background: 'var(--bg-primary)', overflow: 'hidden', border: '3px solid var(--accent-primary)' }}>
                  {searchResult.driver.driver_pic_url ? (
                    <img src={resolveAssetUrl(searchResult.driver.driver_pic_url)} alt="Driver" style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
                  ) : (
                    <div style={{ width: '100%', height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center' }}><User size={40} color="var(--text-secondary)"/></div>
                  )}
                </div>
                <div>
                  <h3 className="text-gradient" style={{ fontSize: '1.5rem', margin: 0, display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                    {searchResult.driver.name}
                    <div style={{ width: '10px', height: '10px', borderRadius: '50%', background: searchResult.driver.is_online ? 'var(--success)' : 'var(--text-secondary)' }} title={searchResult.driver.is_online ? 'Online' : 'Offline'}></div>
                  </h3>
                  <p style={{ color: 'var(--text-secondary)', margin: '0.25rem 0' }}>ID: {searchResult.driver.id}</p>
                  <p style={{ color: 'var(--text-secondary)', margin: '0.25rem 0' }}>📞 {searchResult.driver.phone}</p>
                  <p style={{ color: 'var(--text-secondary)', margin: '0.25rem 0 0.5rem 0' }}>🚗 {searchResult.driver.vehicle_type} ({searchResult.driver.vehicle_plate})</p>
                  <span className={`badge ${searchResult.driver.account_status === 'APPROVED' ? 'badge-approved' : (searchResult.driver.account_status === 'SUSPENDED' ? 'badge-danger' : 'badge-pending')}`}>
                    {searchResult.driver.account_status}
                  </span>
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.5rem', marginBottom: '1.5rem' }}>
                 <button className="btn btn-secondary" onClick={() => openDocs(searchResult.driver)}>
                   <FileText size={16} /> Docs
                 </button>
                 <button className="btn btn-secondary" onClick={() => openHistory(searchResult.driver)}>
                   <Clock size={16} /> History
                 </button>
                 <button className="btn btn-secondary" style={{ gridColumn: 'span 2' }} onClick={() => openEdit(searchResult.driver)}>
                   <User size={16} /> Edit Profile
                 </button>
              </div>

              <h4 style={{ marginBottom: '1rem' }}>Ratings Breakdown</h4>
              <div style={{ padding: '1rem', background: 'var(--bg-primary)', borderRadius: 'var(--radius-md)' }}>
                {renderRatingBar(5, searchResult.driver.five_stars || 0, 100)}
                {renderRatingBar(4, searchResult.driver.four_stars || 0, 100)}
                {renderRatingBar(3, searchResult.driver.three_stars || 0, 100)}
                {renderRatingBar(2, searchResult.driver.two_stars || 0, 100)}
                {renderRatingBar(1, searchResult.driver.one_star || 0, 100)}
              </div>
            </div>

            {/* Right Column: Earnings, Rides, Subscription */}
            <div style={{ flex: '2 1 400px', display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
              
              <div style={{ display: 'flex', gap: '1.5rem' }}>
                <div style={{ flex: 1, background: 'var(--bg-tertiary)', padding: '1.5rem', borderRadius: 'var(--radius-md)' }}>
                  <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem', textTransform: 'uppercase', marginBottom: '0.5rem' }}>Total Earnings</p>
                  <h2 className="text-gradient" style={{ margin: 0, fontSize: '2.5rem' }}>Rs. {searchResult.total_earnings}</h2>
                </div>
                <div style={{ flex: 1, background: 'var(--bg-tertiary)', padding: '1.5rem', borderRadius: 'var(--radius-md)', display: 'flex', justifyContent: 'space-around', alignItems: 'center' }}>
                   <div style={{ textAlign: 'center' }}>
                     <h3 style={{ fontSize: '2rem', color: 'var(--success)', margin: 0 }}>{searchResult.driver.completed_rides || 0}</h3>
                     <p style={{ color: 'var(--text-secondary)', fontSize: '0.8rem', margin: 0 }}>Completed</p>
                   </div>
                   <div style={{ width: '1px', height: '40px', background: 'var(--border-color)' }}></div>
                   <div style={{ textAlign: 'center' }}>
                     <h3 style={{ fontSize: '2rem', color: 'var(--danger)', margin: 0 }}>{searchResult.driver.cancelled_rides || 0}</h3>
                     <p style={{ color: 'var(--text-secondary)', fontSize: '0.8rem', margin: 0 }}>Cancelled</p>
                   </div>
                </div>
              </div>

              {searchResult.active_ride ? (
                <div style={{ padding: '1.5rem', border: '1px solid var(--accent-primary)', borderRadius: 'var(--radius-md)', background: 'rgba(59, 130, 246, 0.05)' }}>
                  <h4 style={{ color: 'var(--accent-primary)', display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '1rem' }}>
                    <Info size={20} /> Current Active Ride (Status: {searchResult.active_ride.status})
                  </h4>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
                    <div>
                      <p style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', margin: '0 0 0.25rem 0' }}>Passenger</p>
                      <p style={{ margin: 0, fontWeight: '500' }}>User ID: {searchResult.active_ride.passenger_id}</p>
                    </div>
                    <div>
                      <p style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', margin: '0 0 0.25rem 0' }}>Fare</p>
                      <p style={{ margin: 0, fontWeight: '500', color: 'var(--success)' }}>Rs. {searchResult.active_ride.fare}</p>
                    </div>
                    <div style={{ gridColumn: 'span 2' }}>
                      <p style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', margin: '0 0 0.25rem 0' }}>Route</p>
                      <p style={{ margin: 0 }}>{searchResult.active_ride.pickup_name} ➔ {searchResult.active_ride.dropoff_name}</p>
                    </div>
                  </div>
                </div>
              ) : (
                <div style={{ padding: '1.5rem', background: 'var(--bg-tertiary)', borderRadius: 'var(--radius-md)', display: 'flex', alignItems: 'center', gap: '1rem' }}>
                  <Info size={24} color="var(--text-secondary)" />
                  <p style={{ margin: 0, color: 'var(--text-secondary)' }}>No active ride at the moment.</p>
                </div>
              )}

              <div style={{ padding: '1.5rem', background: 'var(--bg-tertiary)', borderRadius: 'var(--radius-md)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div>
                  <h4 style={{ margin: '0 0 0.25rem 0' }}>Subscription & Status</h4>
                  {searchResult.driver.payment_due ? (
                      <p style={{ margin: '0.25rem 0 0 0', color: 'var(--danger)', fontSize: '0.9rem', fontWeight: 'bold' }}>⚠️ Payment is overdue!</p>
                  ) : (
                      <p style={{ margin: 0, color: 'var(--text-secondary)', fontSize: '0.9rem' }}>
                        Expires in: <strong style={{ color: 'var(--warning)' }}>{searchResult.expires_in_days || 0} Days</strong>
                      </p>
                  )}
                </div>
                <div style={{ display: 'flex', gap: '0.5rem', flexDirection: 'column' }}>
                  {searchResult.driver.payment_due ? (
                    <button className="btn btn-success" onClick={() => handleSettlePayment(searchResult.driver.id)}>
                      <CheckCircle size={16} /> Mark as Settled
                    </button>
                  ) : (
                    <button className="btn btn-warning" onClick={() => handleRequestPayment(searchResult.driver.id)}>
                      <Info size={16} /> Request Payment
                    </button>
                  )}
                  <button className="btn btn-primary" onClick={() => {
                    const msg = prompt("Enter notification message:");
                    if(msg) {
                      api.post(`/admin/drivers/${searchResult.driver.id}/notify`, { title: "Admin Message", message: msg })
                        .then(() => alert("Notification sent"))
                        .catch(() => alert("Failed to send notification"));
                    }
                  }}>
                    <MessageSquare size={16} /> Send Notification
                  </button>
                  <button className="btn btn-secondary" onClick={() => openFeedback(searchResult.driver)}>
                    <Star size={16} /> View Feedbacks
                  </button>
                  <button 
                    className={searchResult.driver.account_status === 'SUSPENDED' ? "btn btn-success" : "btn btn-danger"} 
                    onClick={() => handleSuspend(searchResult.driver.id, searchResult.driver.account_status === 'SUSPENDED')}
                  >
                    <AlertTriangle size={16} /> {searchResult.driver.account_status === 'SUSPENDED' ? 'Unsuspend' : 'Suspend'}
                  </button>
                </div>
              </div>

            </div>
          </div>
        )}
      </div>

      <div className="glass-card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.5rem', flexWrap: 'wrap', gap: '1rem' }}>
          <h3 style={{ margin: 0 }}>All Drivers</h3>
          
          <div style={{ display: 'flex', gap: '1rem', alignItems: 'center' }}>
            <input 
              type="text" 
              className="input-field" 
              placeholder="Search Name, ID or Plate..." 
              value={tableSearch}
              onChange={(e) => {
                setTableSearch(e.target.value);
                setCurrentPage(1);
              }}
              style={{ width: '250px' }}
            />
            
            <div style={{ display: 'flex', gap: '0.5rem' }}>
              {['All', 'Car', 'Tuk', 'Bike'].map(type => (
                  <button 
                    key={type} 
                    className={`btn ${vehicleFilter === type ? 'btn-primary' : 'btn-secondary'}`}
                    style={{ padding: '0.4rem 1rem', borderRadius: '20px' }}
                    onClick={() => {
                      setVehicleFilter(type);
                      setCurrentPage(1);
                    }}
                  >
                    {type}
                  </button>
              ))}
            </div>
          </div>
        </div>

        {loading ? (
          <p>Loading drivers...</p>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Name</th>
                  <th>Vehicle</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {paginatedDrivers.map(driver => (
                  <tr key={driver.id}>
                    <td style={{ fontWeight: '500' }}>{driver.id}</td>
                    <td>{driver.name}</td>
                    <td>{driver.vehicle_type} ({driver.vehicle_plate})</td>
                    <td>
                      <span className={`badge ${driver.account_status === 'APPROVED' ? 'badge-approved' : (driver.account_status === 'SUSPENDED' ? 'badge-danger' : 'badge-pending')}`}>
                        {driver.account_status}
                      </span>
                    </td>
                    <td>
                      <div style={{ display: 'flex', gap: '0.5rem' }}>
                        <button className="btn btn-secondary" style={{ padding: '0.4rem 0.8rem', fontSize: '0.8rem' }} onClick={() => openDocs(driver)}>
                          <FileText size={14} /> Docs
                        </button>
                          {driver.account_status === 'PENDING' && (
                            <div style={{ display: 'flex', gap: '0.5rem' }}>
                              <button 
                                className="btn btn-success" 
                                style={{ padding: '0.4rem 0.8rem', fontSize: '0.8rem' }}
                                onClick={() => handleApprove(driver.id)}
                              >
                                <CheckCircle size={14} /> Approve
                              </button>
                              <button 
                                className="btn btn-danger" 
                                style={{ padding: '0.4rem 0.8rem', fontSize: '0.8rem' }}
                                onClick={() => handleReject(driver.id)}
                              >
                                <XCircle size={14} /> Reject
                              </button>
                            </div>
                          )}
                      </div>
                    </td>
                  </tr>
                ))}
                {paginatedDrivers.length === 0 && (
                   <tr><td colSpan="5" style={{ textAlign: 'center', padding: '2rem', color: 'var(--text-secondary)' }}>No drivers found for this category.</td></tr>
                )}
              </tbody>
            </table>
            
            {totalPages > 1 && (
              <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', gap: '1rem', marginTop: '1.5rem' }}>
                <button 
                  className="btn btn-secondary" 
                  disabled={currentPage === 1}
                  onClick={() => setCurrentPage(prev => prev - 1)}
                >
                  Previous
                </button>
                <span style={{ color: 'var(--text-secondary)' }}>Page {currentPage} of {totalPages}</span>
                <button 
                  className="btn btn-secondary" 
                  disabled={currentPage === totalPages}
                  onClick={() => setCurrentPage(prev => prev + 1)}
                >
                  Next
                </button>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Documents Modal */}
      {showDocsModal && selectedDriver && (
        <div style={{ position: 'fixed', top: 0, left: 0, right: 0, bottom: 0, background: 'rgba(0,0,0,0.8)', zIndex: 100, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '2rem' }}>
          <div style={{ background: 'var(--bg-secondary)', borderRadius: 'var(--radius-lg)', width: '100%', maxWidth: '900px', maxHeight: '90vh', overflowY: 'auto', padding: '2rem', border: '1px solid var(--border-color)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.5rem' }}>
              <h3 style={{ margin: 0 }}>Driver Documents: {selectedDriver.name}</h3>
              <button onClick={() => setShowDocsModal(false)} style={{ background: 'none', border: 'none', color: 'white', cursor: 'pointer' }}><XCircle size={28} /></button>
            </div>

            <div style={{ background: 'rgba(239, 68, 68, 0.1)', border: '1px solid var(--danger)', padding: '1rem', borderRadius: 'var(--radius-md)', marginBottom: '2rem' }}>
              <h4 style={{ color: 'var(--danger)', margin: '0 0 0.5rem 0' }}>Confidential Information</h4>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '1rem' }}>
                <div>
                  <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem', margin: '0 0 0.25rem 0' }}>Driver Name</p>
                  <p style={{ margin: 0, fontWeight: '500' }}>{selectedDriver.name}</p>
                </div>
                <div>
                  <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem', margin: '0 0 0.25rem 0' }}>Phone Number</p>
                  <p style={{ margin: 0, fontWeight: '500' }}>{selectedDriver.phone}</p>
                </div>
                <div>
                  <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem', margin: '0 0 0.25rem 0' }}>NIC Number</p>
                  <p style={{ margin: 0, fontWeight: '500', fontFamily: 'monospace', color: 'var(--accent-primary)' }}>{selectedDriver.nic_number || 'N/A'}</p>
                </div>
              </div>
            </div>
            
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(250px, 1fr))', gap: '1.5rem' }}>
              <DocView title="Driver Photo" url={selectedDriver.driver_pic_url} />
              <DocView title="Vehicle Book" url={selectedDriver.book_url} />
              <DocView title="License (Front)" url={selectedDriver.license_front_url} />
              <DocView title="License (Back)" url={selectedDriver.license_back_url} />
              <DocView title="Insurance" url={selectedDriver.insurance_url} />
              <DocView title="Vehicle Photo 1" url={selectedDriver.vehicle_pic1_url} />
              <DocView title="Vehicle Photo 2" url={selectedDriver.vehicle_pic2_url} />
            </div>
          </div>
        </div>
      )}

      {/* Feedback Modal */}
      {showFeedbackModal && selectedDriver && (
        <div style={{ position: 'fixed', top: 0, left: 0, right: 0, bottom: 0, background: 'rgba(0,0,0,0.8)', zIndex: 100, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '2rem' }}>
          <div style={{ background: 'var(--bg-secondary)', borderRadius: 'var(--radius-lg)', width: '100%', maxWidth: '600px', maxHeight: '90vh', overflowY: 'auto', padding: '2rem', border: '1px solid var(--border-color)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.5rem' }}>
              <h3 style={{ margin: 0 }}>Passenger Feedback: {selectedDriver.name}</h3>
              <button onClick={() => setShowFeedbackModal(false)} style={{ background: 'none', border: 'none', color: 'white', cursor: 'pointer' }}><XCircle size={28} /></button>
            </div>
            
            {feedbacks.length === 0 ? (
               <p style={{ color: 'var(--text-secondary)', textAlign: 'center', padding: '2rem 0' }}>No feedback available for this driver yet.</p>
            ) : (
               <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                 {feedbacks.map(fb => (
                    <div key={fb.id} style={{ background: 'var(--bg-primary)', padding: '1rem', borderRadius: 'var(--radius-md)' }}>
                       <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.5rem' }}>
                          <span style={{ fontWeight: '500' }}>{fb.passenger_name}</span>
                          <span style={{ color: 'var(--warning)', fontWeight: 'bold' }}>{fb.rating} ★</span>
                       </div>
                       <p style={{ margin: 0, color: 'var(--text-secondary)' }}>"{fb.comment}"</p>
                       <small style={{ color: 'var(--text-secondary)', fontSize: '0.75rem', marginTop: '0.5rem', display: 'block' }}>
                          {new Date(fb.created_at).toLocaleString()}
                       </small>
                    </div>
                 ))}
               </div>
            )}
          </div>
        </div>
      )}

      {/* Trip History Modal */}
      {showHistoryModal && selectedDriver && (
        <div style={{ position: 'fixed', top: 0, left: 0, right: 0, bottom: 0, background: 'rgba(0,0,0,0.8)', zIndex: 100, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '2rem' }}>
          <div style={{ background: 'var(--bg-secondary)', borderRadius: 'var(--radius-lg)', width: '100%', maxWidth: '900px', maxHeight: '90vh', overflowY: 'auto', padding: '2rem', border: '1px solid var(--border-color)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.5rem' }}>
              <h3 style={{ margin: 0 }}>Trip History: {selectedDriver.name}</h3>
              <button onClick={() => setShowHistoryModal(false)} style={{ background: 'none', border: 'none', color: 'white', cursor: 'pointer' }}><XCircle size={28} /></button>
            </div>
            
            {tripHistory.length === 0 ? (
               <p style={{ color: 'var(--text-secondary)', textAlign: 'center', padding: '2rem 0' }}>No trips completed by this driver yet.</p>
            ) : (
               <table className="data-table">
                 <thead>
                   <tr>
                     <th>Date</th>
                     <th>Route</th>
                     <th>Fare</th>
                     <th>Status</th>
                   </tr>
                 </thead>
                 <tbody>
                   {tripHistory.map(trip => (
                     <tr key={trip.id}>
                       <td>{new Date(trip.created_at).toLocaleDateString()}</td>
                       <td>{trip.pickup_name} ➔ {trip.dropoff_name}</td>
                       <td>Rs. {trip.fare || 0}</td>
                       <td>
                         <span className={`badge ${trip.status === 'COMPLETED' ? 'badge-approved' : (trip.status === 'CANCELLED' ? 'badge-danger' : 'badge-pending')}`}>
                            {trip.status}
                         </span>
                       </td>
                     </tr>
                   ))}
                 </tbody>
               </table>
            )}
          </div>
        </div>
      )}

      {/* Edit Profile Modal */}
      {showEditModal && selectedDriver && (
        <div className="modal-overlay">
          <div className="modal-content" style={{ maxWidth: '600px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '1.5rem' }}>
              <h3 style={{ margin: 0 }}>Advanced Profile Settings: {selectedDriver.name}</h3>
              <button className="btn btn-secondary" onClick={() => setShowEditModal(false)}><XCircle size={20} /></button>
            </div>
            
            <div style={{ display: 'flex', gap: '1rem', borderBottom: '1px solid var(--border-color)', paddingBottom: '1rem', marginBottom: '1.5rem' }}>
               <button 
                 className={`btn ${editTab === 'notes' ? 'btn-primary' : 'btn-secondary'}`} 
                 onClick={() => setEditTab('notes')}
               >
                 Internal Notes
               </button>
               <button 
                 className={`btn ${editTab === 'security' ? 'btn-primary' : 'btn-secondary'}`} 
                 onClick={() => setEditTab('security')}
               >
                 Security & Access
               </button>
            </div>

            {editTab === 'notes' && (
              <div>
                <p style={{ color: 'var(--text-secondary)', marginBottom: '1rem' }}>
                  These notes are visible only to administrators. Use this to track driver behavior, warnings, or special arrangements.
                </p>
                <textarea 
                  className="input-field" 
                  rows="6" 
                  value={adminNotes}
                  onChange={(e) => setAdminNotes(e.target.value)}
                  placeholder="Enter internal notes about this driver..."
                  style={{ width: '100%', marginBottom: '1.5rem', resize: 'vertical' }}
                />
                <button className="btn btn-primary" onClick={handleSaveNotes} style={{ width: '100%' }}>
                  Save Internal Notes
                </button>
              </div>
            )}

            {editTab === 'security' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
                <div style={{ padding: '1rem', background: 'rgba(239, 68, 68, 0.05)', border: '1px solid var(--danger)', borderRadius: 'var(--radius-md)' }}>
                  <h4 style={{ color: 'var(--danger)', margin: '0 0 0.5rem 0' }}>Force Logout</h4>
                  <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem', marginBottom: '1rem' }}>
                    Instantly log out the driver from all active sessions and devices. Useful if their phone is lost or compromised.
                  </p>
                  <button className="btn btn-danger" onClick={handleForceLogout}>Force Logout Devices</button>
                </div>
                
                <div style={{ padding: '1rem', background: 'var(--bg-tertiary)', borderRadius: 'var(--radius-md)' }}>
                  <h4 style={{ margin: '0 0 0.5rem 0' }}>Password Reset</h4>
                  <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem', marginBottom: '1rem' }}>
                    Send a secure link via SMS/Telegram to the driver so they can reset their password.
                  </p>
                  <button className="btn btn-secondary" onClick={handleResetPassword}>Send Password Reset Link</button>
                </div>
              </div>
            )}

          </div>
        </div>
      )}

    </div>
  );
}

function DocView({ title, url }) {
  const resolvedUrl = resolveAssetUrl(url);
  const [isExpanded, setIsExpanded] = useState(false);
  return (
    <div style={{ background: 'var(--bg-primary)', padding: '1rem', borderRadius: 'var(--radius-md)', border: '1px solid var(--border-color)' }}>
      <p style={{ margin: '0 0 1rem 0', fontWeight: '500', color: 'var(--text-secondary)' }}>{title}</p>
      {resolvedUrl ? (
        <>
          <img onClick={() => setIsExpanded(true)} src={resolvedUrl} alt={title} style={{ width: '100%', height: '150px', objectFit: 'cover', borderRadius: 'var(--radius-md)', cursor: 'pointer' }} />
          {isExpanded && (
            <div style={{ position: 'fixed', top: 0, left: 0, right: 0, bottom: 0, background: 'rgba(0,0,0,0.9)', zIndex: 999, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center' }}>
              <div style={{ position: 'absolute', top: '20px', right: '20px', display: 'flex', gap: '1rem' }}>
                <a href={resolvedUrl} download={`${title}.jpg`} className="btn btn-success" style={{ textDecoration: 'none' }}>Download</a>
                <button onClick={() => setIsExpanded(false)} className="btn btn-danger">Close</button>
              </div>
              <img src={resolvedUrl} alt={title} style={{ maxWidth: '90%', maxHeight: '90%', objectFit: 'contain' }} />
            </div>
          )}
        </>
      ) : (
        <div style={{ width: '100%', height: '150px', display: 'flex', alignItems: 'center', justifyContent: 'center', background: 'rgba(255,255,255,0.05)', borderRadius: 'var(--radius-md)', color: 'var(--text-secondary)' }}>
          No Document Provided
        </div>
      )}
    </div>
  );
}
