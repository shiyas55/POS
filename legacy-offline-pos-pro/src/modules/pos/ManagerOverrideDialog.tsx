import { ShieldAlert } from 'lucide-react';
import { api } from '../../services/api';
import { Modal, Field, Form, Submit } from '../../components/ui';

export function ManagerOverrideDialog({
  permission,
  actionLabel,
  onAuthorized,
  onClose,
}: {
  permission: string;
  actionLabel: string;
  onAuthorized: (overrideToken: string, authorizedBy: string) => void;
  onClose: () => void;
}) {
  return (
    <Modal title="Manager authorization required" onClose={onClose}>
      <Form
        onSubmit={async (f) => {
          const res = await api('authorize', {
            username: String(f.get('username')),
            password: String(f.get('password')),
            permission,
          });
          onAuthorized(res.override_token, res.authorized_by);
        }}
      >
        <div className="modal-body">
          <div className="info-box">
            <ShieldAlert size={16} className="inline" /> Enter an Administrator or Manager account
            to authorize: <b>{actionLabel}</b>.
          </div>
          <Field label="Authorizing username">
            <input name="username" required autoFocus autoComplete="off" />
          </Field>
          <Field label="Password">
            <input name="password" type="password" required autoComplete="off" />
          </Field>
        </div>
        <footer>
          <button type="button" className="button" onClick={onClose}>
            Cancel
          </button>
          <Submit>Authorize</Submit>
        </footer>
      </Form>
    </Modal>
  );
}
