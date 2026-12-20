// frontend/src/components/Modal.jsx
export default function Modal({ title, children, onClose, disabledClose = false }) {
  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      onClick={(e) => {
        if (e.target === e.currentTarget && !disabledClose && onClose) {
          onClose();
        }
      }}
    >
      <div className="modal-card">
        <header className="flex justify-between items-center mb-md">
          <h3 className="text-lg text-bold">{title}</h3>
          <button
            className="btn-ghost"
            onClick={onClose}
            disabled={disabledClose}
            aria-label="Close"
          >
            ✕
          </button>
        </header>

        {children}
      </div>
    </div>
  );
}
