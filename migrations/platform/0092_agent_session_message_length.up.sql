-- Agent-session assistant text may be up to 65536 characters (was 16000).
ALTER TABLE platform_conversation.session_messages DROP CONSTRAINT IF EXISTS session_messages_text_check;
ALTER TABLE platform_conversation.session_messages ADD CONSTRAINT session_messages_text_check
    CHECK (char_length(text) BETWEEN 1 AND 65536 AND text ~ '[^[:space:]]');
