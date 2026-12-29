// frontend/src/features/reports/RentRollTable.jsx
//
// Dec 2026: the date under the status badge shows the lease period. It read
// row.start_date, which the rent roll doesn't send (it sends lease_start /
// lease_period), so it always showed "-".
import React from "react";
import { useNavigate } from "react-router-dom";

const money = (n) =>
  "KES " +
  Number(n || 0).toLocaleString("en-US", {
    maximumFractionDigits: 0,
  });

function initials(name = "") {
  return name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((word) => word[0])
    .join("")
    .toUpperCase();
}

function StatusBadge({ status }) {
  const value = String(status || "").toLowerCase();

  let background = "#f3f4f6";
  let color = "#374151";

  if (value === "active") {
    background = "#dcfce7";
    color = "#166534";
  }

  if (value === "terminated") {
    background = "#fee2e2";
    color = "#991b1b";
  }

  if (value === "pending") {
    background = "#fef3c7";
    color = "#92400e";
  }

  return (
    <span
      style={{
        padding: ".35rem .75rem",
        borderRadius: "999px",
        fontWeight: 600,
        fontSize: ".82rem",
        background,
        color,
      }}
    >
      {status}
    </span>
  );
}

function BalanceBadge({ balance }) {
  const value = Number(balance || 0);

  let label = "Settled";
  let background = "#dcfce7";
  let color = "#166534";

  if (value > 0) {
    label = "Outstanding";
    background = "#fee2e2";
    color = "#991b1b";
  }

  if (value < 0) {
    label = "Credit";
    background = "#dbeafe";
    color = "#1d4ed8";
  }

  return (
    <div>
      <div
        style={{
          display: "inline-block",
          padding: ".3rem .65rem",
          borderRadius: "999px",
          fontSize: ".75rem",
          fontWeight: 600,
          marginBottom: ".35rem",
          background,
          color,
        }}
      >
        {label}
      </div>

      <div className="text-bold">
        {money(Math.abs(value))}
      </div>
    </div>
  );
}

export default function RentRollTable({ rows }) {
  const navigate = useNavigate();
  return (
    <table className="staff-table">
      <thead>
        <tr>
          <th></th>
          <th>Tenant</th>
          <th>Property</th>
          <th>Monthly Rent</th>
          <th>Deposit Held</th>
          <th>Outstanding Rent</th>
          <th>Other Outstanding</th>
          <th>Total Outstanding</th>
          <th>Lease</th>
        </tr>
      </thead>

      <tbody>
        {rows.map((row) => (
          <tr
            key={row.lease_id}
            onClick={() => navigate(`/owner/leases/${row.lease_id}`)}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                navigate(`/owner/leases/${row.lease_id}`);
              }
            }}
            tabIndex={0}
            role="button"
            aria-label={`View details for ${row.tenant_name || "tenant"}`}
            style={{ cursor: "pointer" }}
          >
            <td>
              <span aria-hidden="true" style={{ fontSize: "1.1rem", color: "#2563eb" }}>
                ›
              </span>
            </td>
            <td>
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: ".75rem",
                }}
              >
                <div
                  style={{
                    width: 42,
                    height: 42,
                    borderRadius: "50%",
                    background: "#2563eb",
                    color: "#fff",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    fontWeight: 700,
                    fontSize: ".9rem",
                  }}
                >
                  {initials(row.tenant_name || "")}
                </div>

                <div>
                  <div className="text-bold">
                    {row.tenant_name || "Unknown"}
                  </div>

                  <div className="text-muted">
                    Lease Tenant
                  </div>
                </div>
              </div>
            </td>

            {/* Property */}
            <td>
              <div className="text-bold">
                {row.property_name}
              </div>

              <div className="text-muted">
                Unit {row.unit_name}
              </div>
            </td>

            {/* Rent */}
            <td>
              <div className="text-bold">
                {money(row.monthly_rent)}
              </div>

              <div className="text-muted">
                Monthly
              </div>
            </td>

            {/* Deposit */}
            <td>
              <div className="text-bold">
                {money(row.deposit_held)}
              </div>

              <div className="text-muted">
                Received{row.deposit_owed > 0 ? ` · ${money(row.deposit_owed)} owed` : ""}
              </div>
            </td>

            {/* Outstanding rent (rent-only) */}
            <td>
              <div className="text-bold">
                {money(row.balance)}
              </div>
              <div className="text-muted">Rent</div>
            </td>

            {/* Other outstanding charges (deposits, fees, utilities) */}
            <td>
              <div className="text-bold">
                {money(row.other_outstanding ?? 0)}
              </div>
              <div className="text-muted">Other</div>
            </td>

            {/* Total outstanding across all unpaid charge types */}
            <td>
              <div className="text-bold">
                {money(row.total_outstanding ?? row.balance)}
              </div>
              <div className="text-muted">All types</div>
            </td>

            {/* Lease */}
            <td>
              <StatusBadge
                status={row.status}
              />

              <div
                className="text-muted"
                style={{
                  marginTop: ".6rem",
                  fontSize: ".8rem",
                }}
              >
                {row.lease_period || row.lease_start || "-"}
              </div>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}