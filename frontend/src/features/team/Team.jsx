/*frontend\src\features\team\team.jsx*/

import { useEffect, useMemo, useState } from "react";
import {
  getMyOrganization,
  inviteUser,
  getInvitations,
} from "../../api/organizations";
// import "./Team.css";
import { FiX } from "react-icons/fi";
import Pagination from "../../components/Pagination";
import SEO from "../../components/SEO";

const INVITABLE_ROLES = ["PROPERTY_MANAGER", "FINANCE", "TENANT"];

const PER_PAGE = 25;

export default function Team() {
  const [org, setOrg] = useState(null);
  const [members, setMembers] = useState([]);
  const [invitations, setInvitations] = useState([]);
  const [myRole, setMyRole] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  // Invite form
  const [inviteEmail, setInviteEmail] = useState("");
  const [invitePhone, setInvitePhone] = useState("");
  const [inviteRole, setInviteRole] = useState("PROPERTY_MANAGER");
  const [inviting, setInviting] = useState(false);

  // Member list filters
  const [roleFilter, setRoleFilter] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);

  const fetchData = async () => {
    try {
      setLoading(true);
      const [orgData, invData] = await Promise.all([
        getMyOrganization(),
        getInvitations(),
      ]);

      setOrg(orgData.organization);
      setMembers(orgData.members);
      setMyRole(orgData.my_role);
      setInvitations(invData);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load organization");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  useEffect(() => {
    setPage(1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search, roleFilter]);

  const roleOptions = useMemo(() => {
    const set = new Set();
    members.forEach((m) => {
      const roleName = m.role || "";
      if (roleName) set.add(roleName);
    });
    return Array.from(set).sort();
  }, [members]);

  const filteredByRole = useMemo(() => {
    if (!roleFilter) return members;
    return members.filter((m) => m.role === roleFilter);
  }, [members, roleFilter]);

  const filtered = useMemo(() => {
    if (!search) return filteredByRole;
    const q = search.toLowerCase();
    return filteredByRole.filter((m) =>
      [m.full_name, m.name, m.email, m.phone, m.role]
        .some(v => v != null && String(v).toLowerCase().includes(q))
    );
  }, [filteredByRole, search]);

  if (loading) return <p>Loading team...</p>;

  const pending = invitations.filter((i) => i.status === "pending");

  const handleInvite = async (e) => {
    e.preventDefault();
    setError("");
    setInviting(true);

    try {
      const data = await inviteUser(inviteEmail, invitePhone, inviteRole);
      setSuccess(data.message);
      setInviteEmail("");
      setInvitePhone("");
      await fetchData();
      setTimeout(() => setSuccess(""), 4000);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to send invitation");
    } finally {
      setInviting(false);
    }
  };

  const totalPages = Math.ceil(filtered.length / PER_PAGE);
  const paginated = filtered.slice((page - 1) * PER_PAGE, page * PER_PAGE);

  const showingFrom = filtered.length === 0 ? 0 : (page - 1) * PER_PAGE + 1;
  const showingTo = Math.min(page * PER_PAGE, filtered.length);

  return (
    <section className="team-page">
      <SEO title="Team · AlphaOne" />
      <h2>Team</h2>
      <p className="text-muted">{org?.name}</p>

      {success && <div className="success-banner">{success}</div>}
      {error && <div className="error-text">{error}</div>}

      {/* ─── Invite Form (Landlords only) ─── */}
      {myRole === "LANDLORD" && (
        <div className="card invite-section">
          <h3>Invite Team Member</h3>
          <div className="invite-form">
            <input
              className="input"
              type="phone"
              placeholder="WhatsApp phone number"
              value={invitePhone}
              onChange={(e) => setInvitePhone(e.target.value)}
              required
            />
            <input
              className="input"
              type="email"
              placeholder="Email address"
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              required
            />
            <select
              className="input"
              value={inviteRole}
              onChange={(e) => setInviteRole(e.target.value)}
            >
              {INVITABLE_ROLES.map((r) => (
                <option key={r} value={r}>
                  {r.replace("_", " ")}
                </option>
              ))}
            </select>
            <button
              className="btn btn-primary btn-sm"
              onClick={handleInvite}
              disabled={inviting || !inviteEmail}
            >
              {inviting ? "Sending..." : "Send Invite"}
            </button>
          </div>
        </div>
      )}

      {/* ─── Members ─── */}
      <div className="card">
        <h3>Members</h3>

        {/* Filters + Search */}
        <div className="filter-search-row">
          <select
            className="input filter-dropdown"
            value={roleFilter}
            onChange={(e) => setRoleFilter(e.target.value)}
            aria-label="Filter members by role"
          >
            <option value="">All roles</option>
            {roleOptions.map((r) => (
              <option key={r} value={r}>{r.replace("_", " ")}</option>
            ))}
          </select>

          <div className="search-field-with-clear" style={{ maxWidth: 360 }}>
            <input
              className="input"
              type="search"
              placeholder="Search name, email, phone, role…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            {search && (
              <button
                type="button"
                className="search-clear-btn"
                onClick={() => setSearch("")}
                aria-label="Clear search"
              >
                <FiX size={16} />
              </button>
            )}
          </div>
        </div>

        <div className="text-sm text-muted mb-sm">
          Showing {showingFrom}–{showingTo} of {filtered.length}
        </div>

        {/* Desktop */}
        <div className="hidden-mobile">
          <table className="team-table">
            <thead>
              <tr>
                <th>Email</th>
                <th>Role</th>
              </tr>
            </thead>
            <tbody>
              {paginated.map((m) => (
                <tr key={m.user_id}>
                  <td>{m.email}</td>
                  <td>
                    <span className={`role-badge role-${m.role.toLowerCase()}`}>
                      {m.role.replace("_", " ")}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Mobile */}
        <div className="hidden-desktop team-cards">
          {paginated.map((m) => (
            <div key={m.user_id} className="team-card">
              <strong>{m.email}</strong>
              <span className={`role-badge role-${m.role.toLowerCase()}`}>
                {m.role.replace("_", " ")}
              </span>
            </div>
          ))}
        </div>
      </div>

      {totalPages > 1 && (
        <Pagination
          currentPage={page}
          totalPages={totalPages}
          onPageChange={setPage}
        />
      )}

      {/* ─── Pending Invitations ─── */}
      {pending.length > 0 && (
        <div className="card">
          <h3>Pending Invitations</h3>

          {/* Desktop — same table structure as Members so the role pills
              line up in a real column instead of floating per-row. */}
          <div className="hidden-mobile">
            <table className="team-table">
              <thead>
                <tr>
                  <th>Email</th>
                  <th>Role</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {pending.map((inv) => (
                  <tr key={inv.id}>
                    <td>{inv.email}</td>
                    <td>
                      <span className={`role-badge role-${inv.role.toLowerCase()}`}>
                        {inv.role.replace("_", " ")}
                      </span>
                    </td>
                    <td>
                      <span className="badge-pending">Pending</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Mobile */}
          <div className="hidden-desktop team-cards">
            {pending.map((inv) => (
              <div key={inv.id} className="team-card">
                <strong>{inv.email}</strong>
                <span className={`role-badge role-${inv.role.toLowerCase()}`}>
                  {inv.role.replace("_", " ")}
                </span>
                <span className="badge-pending">Pending</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
