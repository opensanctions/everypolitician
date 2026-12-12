'use client';

import { useState } from 'react';
import {
  Alert,
  Button,
  FormControl,
  InputGroup,
  Modal,
  ModalBody,
  ModalFooter,
  ModalHeader,
  ModalTitle,
} from 'react-bootstrap';

import { CADRE_URL } from '@/lib/constants';
import styles from '@/styles/admin/SecretDialog.module.scss';

/**
 * Show a new secret once, until the admin says they have copied it.
 *
 * cadre keeps only the secret's hash, so this is the only time anyone sees it. The
 * dialog closes only through its button: a stray click outside must not lose it.
 */
export default function SecretDialog({
  title,
  subject,
  secret,
  own = false,
  onClose,
}: {
  title: string;
  subject: string;
  secret: string;
  own?: boolean;
  onClose: () => void;
}) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    await navigator.clipboard.writeText(secret);
    setCopied(true);
  };
  return (
    <Modal
      show
      backdrop="static"
      keyboard={false}
      aria-labelledby="secret-title"
    >
      <ModalHeader>
        <ModalTitle id="secret-title" className={styles.title}>
          {title}
        </ModalTitle>
        <span className={styles.subject}>{subject}</span>
      </ModalHeader>
      <ModalBody className={styles.body}>
        <Alert variant="warning" className="mb-0">
          Copy the secret now. cadre stores only its hash, so it cannot be shown
          again; a lost secret is rotated.
          {own &&
            ' It acts as you, with your roles, until you replace it. To run admin locally, set it as CADRE_DEV_SECRET.'}
        </Alert>
        <InputGroup>
          <FormControl
            className={styles.secret}
            aria-label="Secret"
            readOnly
            value={secret}
          />
          <Button variant="outline-secondary" onClick={copy}>
            {copied ? 'Copied' : 'Copy'}
          </Button>
        </InputGroup>
        <pre className={styles.env}>
          {`export CADRE_API_URL=${CADRE_URL}\nexport CADRE_API_TOKEN=${secret}`}
        </pre>
      </ModalBody>
      <ModalFooter>
        <Button variant="primary" onClick={onClose}>
          I have copied it
        </Button>
      </ModalFooter>
    </Modal>
  );
}
