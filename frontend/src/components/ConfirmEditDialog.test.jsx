// frontend/src/components/ConfirmEditDialog.test.jsx
import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import ConfirmEditDialog from "./ConfirmEditDialog";

const mockOnConfirm = vi.fn();
const mockOnCancel = vi.fn();

const defaultProps = {
  title: "Confirm Edit",
  oldValues: {
    amount: 25000,
    payment_method: "mpesa",
    reference: "REF123",
    payment_date: "2026-01-15",
    payment_type: "rent",
  },
  newValues: {
    amount: 30000,
    payment_method: "cash",
    reference: "REF123",
    payment_date: "2026-01-15",
    payment_type: "rent",
  },
  fieldLabels: {
    amount: "Amount (KES)",
    payment_method: "Payment Method",
    reference: "Reference",
    payment_date: "Payment Date",
    payment_type: "Payment Type",
  },
  onConfirm: mockOnConfirm,
  onCancel: mockOnCancel,
  submitting: false,
};

describe("ConfirmEditDialog", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders old and new values for changed fields only", () => {
    render(<ConfirmEditDialog {...defaultProps} />);

    // Should show changed fields: amount and payment_method
    expect(screen.getByText("Amount (KES)")).toBeInTheDocument();
    expect(screen.getByText("25000")).toBeInTheDocument(); // old
    expect(screen.getByText("30000")).toBeInTheDocument(); // new
    expect(screen.getByText("Payment Method")).toBeInTheDocument();
    expect(screen.getByText("mpesa")).toBeInTheDocument(); // old
    expect(screen.getByText("cash")).toBeInTheDocument(); // new

    // Should NOT show unchanged fields
    expect(screen.queryByText("Reference")).not.toBeInTheDocument();
    expect(screen.queryByText("Payment Date")).not.toBeInTheDocument();
    expect(screen.queryByText("Payment Type")).not.toBeInTheDocument();
  });

  it("calls onConfirm when Confirm edit button is clicked", () => {
    render(<ConfirmEditDialog {...defaultProps} />);

    const confirmBtn = screen.getByText("Confirm edit");
    fireEvent.click(confirmBtn);

    expect(mockOnConfirm).toHaveBeenCalledTimes(1);
    expect(mockOnCancel).not.toHaveBeenCalled();
  });

  it("calls onCancel when Cancel button is clicked", () => {
    render(<ConfirmEditDialog {...defaultProps} />);

    const cancelBtn = screen.getByText("Cancel");
    fireEvent.click(cancelBtn);

    expect(mockOnCancel).toHaveBeenCalledTimes(1);
    expect(mockOnConfirm).not.toHaveBeenCalled();
  });

  it("disables buttons when submitting is true", () => {
    render(<ConfirmEditDialog {...defaultProps} submitting={true} />);

    const confirmBtn = screen.getByText("Saving…");
    const cancelBtn = screen.getByText("Cancel");

    expect(confirmBtn).toBeDisabled();
    expect(cancelBtn).toBeDisabled();
  });

  it("renders nothing when no fields changed", () => {
    const props = {
      ...defaultProps,
      newValues: { ...defaultProps.oldValues }, // same as oldValues
    };
    const { container } = render(<ConfirmEditDialog {...props} />);

    expect(container.firstChild).toBeNull();
  });

  it("shows '—' for null/undefined/empty values", () => {
    const props = {
      ...defaultProps,
      oldValues: { ...defaultProps.oldValues, reference: null },
      newValues: { ...defaultProps.newValues, reference: "" },
    };
    render(<ConfirmEditDialog {...props} />);

    expect(screen.getByText("Reference")).toBeInTheDocument();
    expect(screen.getByText("—")).toBeInTheDocument();
  });
});
