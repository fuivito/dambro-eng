"""Copy Outlook email for the leads in the Dambro master database, without a language model.

Reads one mailbox through Microsoft Graph (read-only), keeps only messages exchanged with companies and
contacts already in the master, cuts quoted history, signatures and disclaimers in code, and stores each
message once through the master's own tool (sync-thread). Claude then only judges the new replies."""
__version__ = "0.1.0"
