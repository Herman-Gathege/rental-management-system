// frontend/src/features/reports/ReportFilters.jsx
//
// Dec 2026 (Item C): Lease Status adds "Ended" for leases that ran to their
// end date (the rent roll now returns them).
// Dec 2026 (Item E): From / To use the shared DateInput. The values and how
// they're sent are unchanged.
// Dec 2026: the report picker is a dropdown here (it replaces the Rent Roll /
// Collection / Vendor / Profitability buttons), and From / To show for every
// report. Lease Status and Tenant Search only apply to the Rent Roll, so they
// only show there. The MUI DateInput carries its own "From" / "To" label, so
// the separate labels above the date fields are gone.
import React from "react";
import SearchBar from "../../components/ui/SearchBar";
import DateInput from "../../components/DateInput";

export default function ReportFilters({
  reports = [],
  reportType,
  setReportType,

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

  showDates = true,
}) {
  const isRentRoll = reportType === "rent-roll";

  return (
    <div className="card mb-md">
      <div
        className="grid gap-md"
        style={{ gridTemplateColumns: "repeat(auto-fit,minmax(200px,1fr))", alignItems: "end" }}
      >
        {/* Report */}
        {reports.length > 0 && (
          <div className="form-group">
            <label htmlFor="report-type">Report</label>
            <select
              id="report-type"
              className="input"
              value={reportType}
              onChange={(e) => setReportType(e.target.value)}
            >
              {reports.map((r) => (
                <option key={r.key} value={r.key}>
                  {r.label}
                </option>
              ))}
            </select>
          </div>
        )}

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

        {/* Status (rent roll only) */}
        {isRentRoll && (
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
        )}

        {/* Search (rent roll only) */}
        {isRentRoll && (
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
        )}

        {/* Date filters */}
        {showDates && (
          <>
            <div className="form-group">
              <DateInput
                id="start"
                ariaLabel="From date"
                label="From"
                value={startDate}
                max={endDate || undefined}
                onChange={(e) =>
                  setStartDate(e.target.value)
                }
              />
            </div>

            <div className="form-group">
              <DateInput
                id="end"
                ariaLabel="To date"
                label="To"
                value={endDate}
                min={startDate || undefined}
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
