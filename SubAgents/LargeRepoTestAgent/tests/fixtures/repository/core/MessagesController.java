package demo;

class MessagesController {
    private MessagesStorage storage;

    void pinMessage(long dialogId, int messageId) {
        storage.updatePinnedMessages(dialogId, messageId);
    }
}
