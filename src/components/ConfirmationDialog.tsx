import { useStore } from '../context/StoreContext';
import { Modal } from './ui';

export function ConfirmationDialog({
  title,
  text,
  onConfirm,
  onClose,
  danger = false,
}: {
  title: string;
  text: string;
  onConfirm: () => Promise<any>;
  onClose: () => void;
  danger?: boolean;
}) {
  const { busy, notify } = useStore();
  return (
    <Modal title={title} onClose={onClose}>
      <div className="modal-body">
        <p>{text}</p>
      </div>
      <footer>
        <button type="button" className="button" onClick={onClose}>
          Cancel
        </button>
        <button
          type="button"
          disabled={busy}
          className={`button ${danger ? 'danger' : 'primary'}`}
          onClick={async () => {
            try {
              await onConfirm();
              onClose();
            } catch (e) {
              notify(String(e), true);
            }
          }}
        >
          {title}
        </button>
      </footer>
    </Modal>
  );
}
