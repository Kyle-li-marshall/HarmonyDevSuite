package demo;

class MessagesStorage {
    void updatePinnedMessages(long dialogId, int messageId) {
        savePinnedMessage(dialogId, messageId);
        NotificationCenter.getInstance().postNotificationName(
            NotificationCenter.didLoadPinnedMessages, dialogId, messageId);
    }

    void savePinnedMessage(long dialogId, int messageId) {
        // Synthetic source fixture: no database, server, or executable Android application.
    }
}
