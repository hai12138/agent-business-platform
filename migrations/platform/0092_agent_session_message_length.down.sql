-- Disposable fixture only: rows longer than 16000 characters block this down.
ALTER TABLE platform_conversation.session_messages DROP CONSTRAINT IF EXISTS session_messages_text_check;
ALTER TABLE platform_conversation.session_messages ADD CONSTRAINT session_messages_text_check
    CHECK (char_length(text) BETWEEN 1 AND 16000 AND text ~ '[^[:space:]]');
