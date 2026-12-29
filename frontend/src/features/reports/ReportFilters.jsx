// frontend/src/features/reports/ReportFilters.jsx
//
// Dec 2026 (Item C): Lease Status adds "Ended" for leases that ran to their
// end date (the rent roll now returns them).
import React from "react";
import SearchBar from "../../components/ui/SearchBar";

export default function ReportFilters({
  properties = [],
  propertyId,
  setPropertyId,

  status,
  setStatus,

  search,
  setSearch,

  startDate,
  setStartDate,

  endDate,
  setEndDate,

  showDates = false,
}) {
  return (
    <div className="card mb-md">
      <div
        className="grid gap-md"
        style={{
          gridTemplateColumns: showDates
            ? "repeat(auto-fit,minmax(220px,1fr))"
            : "repeat(auto-fit,minmax(250px,1fr))",
        }}
      >
        {/* Property */}
        <div className="form-group">
          <label htmlFor="property">
            Property
          </label>

          <select
            id="property"
            className="input"
            value={propertyId}
            onChange={(e) => setPropertyId(e.target.value)}
          >
            <option value="">All Properties</option>

            {(properties || []).map((property) => (
              <option
                key={property.id}
                value={property.id}
              >
                {property.name}
              </option>
            ))}
          </select>
        </div>

        {/* Status */}
        <div className="form-group">
          <label htmlFor="status">
            Lease Status
          </label>

          <select
            id="status"
            className="input"
            value={status}
            onChange={(e) => setStatus(e.target.value)}
          >
            <option value="">All</option>
            <option value="active">Active</option>
            <option value="ended">Ended</option>
            <option value="terminated">Terminated</option>
          </select>
        </div>

        {/* Search */}
        <div className="form-group">
          <label htmlFor="search">
            Tenant Search
          </label>

          <SearchBar
            id="search"
            placeholder="Search tenant…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        {/* Date filters */}
        {showDates && (
          <>
            <div className="form-group">
              <label htmlFor="start">
                From
              </label>

              <input
                id="start"
                type="date"
                className="input"
                value={startDate}
                onChange={(e) =>
                  setStartDate(e.target.value)
                }
              />
            </div>

            <div className="form-group">
              <label htmlFor="end">
                To
              </label>

              <input
                id="end"
                type="date"
                className="input"
                value={endDate}
                onChange={(e) =>
                  setEndDate(e.target.value)
                }
              />
            </div>
          </>
        )}
      </div>
    </div>
  );
}
