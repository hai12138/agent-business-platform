# DSH Gateway

This module will package the frozen DSH runtime behind a versioned, platform-owned wire contract. It must not modify DSH Core or expose DSH Session, persistence, database, or private types to callers.

Authorization completes before dispatch. Principal and tenant references remain opaque; credentials, permissions, policies, and Business Rules never enter prompts.
