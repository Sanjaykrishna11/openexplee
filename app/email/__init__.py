"""Email subsystem: account management, SMTP send, IMAP sync, the local
workspace queries, and the AI inbox assistant (summaries, reply drafts,
classification). Passwords are stored Fernet-encrypted; sending through
the assistant is approval-first."""
