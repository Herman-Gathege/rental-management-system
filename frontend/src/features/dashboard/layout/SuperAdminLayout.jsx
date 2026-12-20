// frontend/src/features/dashboard/layout/SuperAdminLayout.jsx
import { useState } from "react";
import { Outlet } from "react-router-dom";
import Sidebar from "./Sidebar";
import Navbar from "./Navbar";
import BottomNav from "../../../components/BottomNav";

export default function SuperAdminLayout({ children }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const toggleMobile = () => setMobileOpen((v) => !v);

  return (
    <div className="dashboard-layout">
      <Sidebar mobileOpen={mobileOpen} onMobileClose={() => setMobileOpen(false)} />
      <div className="dashboard-main">
        <Navbar mobileOpen={mobileOpen} onMobileMenuClick={toggleMobile} />
        <main className="dashboard-content">
          {children ?? <Outlet />}
        </main>
        <BottomNav />
      </div>
    </div>
  );
}
