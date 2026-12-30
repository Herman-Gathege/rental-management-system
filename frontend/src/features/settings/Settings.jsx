// frontend/src/features/settings/Settings.jsx
// Dec 2026 (Item A): page title + breadcrumb via <PageHeader>.
// Dec 2026: Notifications tile (landlord email alerts).
import { Link } from "react-router-dom";
import { FiBell, FiCheckSquare, FiClock, FiTag, FiTruck } from "react-icons/fi";
import SEO from "../../components/SEO";
import PageHeader from "../../components/PageHeader";

export default function Settings() {
  const settingsTiles = [
    {
      title: "Inspection Checklist",
      description: "Customize the items inspectors check during move-in and move-out.",
      icon: <FiCheckSquare size={24} aria-hidden="true" />,
      link: "/owner/settings/checklist",
      colorClass: "", // default blue
    },
    {
      title: "Expense Categories",
      description: "Manage the categories used when recording expenses.",
      icon: <FiTag size={24} aria-hidden="true" />,
      link: "/owner/settings/expense-categories",
      colorClass: "",
    },
    {
      title: "Vendors",
      description: "Manage suppliers and service providers you record expenses against.",
      icon: <FiTruck size={24} aria-hidden="true" />,
      link: "/owner/settings/vendors",
      colorClass: "",
    },
    {
      title: "Notifications",
      description: "Get your alerts by email and add an organization email for copies.",
      icon: <FiBell size={24} aria-hidden="true" />,
      link: "/owner/settings/notifications",
      colorClass: "",
    },
    {
      title: "Activity History",
      description: "View a log of all changes made across the system.",
      icon: <FiClock size={24} aria-hidden="true" />,
      link: "/owner/history",
      colorClass: "tile-purple",
    },
    // Future tiles can be added here: billing defaults, etc.
  ];

  return (
    <section className="properties-page">
      <SEO title="Settings · AlphaOne" />
      <PageHeader
        crumbs={[{ label: "Settings" }]}
        title="Settings"
        subtitle="Manage organization-level configuration for your property portfolio."
      />

      <div className="settings-tiles">
        {settingsTiles.map((tile) => (
          <Link
            key={tile.link}
            to={tile.link}
            className={`card settings-tile ${tile.colorClass}`}
          >
            <div className="settings-tile-icon">{tile.icon}</div>
            <h3 className="settings-tile-title">{tile.title}</h3>
            <p className="text-sm settings-tile-desc">{tile.description}</p>
          </Link>
        ))}
      </div>
    </section>
  );
}
