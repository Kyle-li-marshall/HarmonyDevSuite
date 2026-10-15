package demo;

class ChatActivity {
    private MessagesController controller;
    private long dialogId;
    private boolean pinnedVisible;

    void createView() {
        setTitle(R.string.PinMessage);
        NotificationCenter.getInstance().addObserver(this, NotificationCenter.didLoadPinnedMessages);
    }

    void onPinClick(int messageId) {
        controller.pinMessage(dialogId, messageId);
    }

    void didReceivedNotification(int id, long targetDialog) {
        if (id == NotificationCenter.didLoadPinnedMessages && targetDialog == dialogId) {
            updatePinnedMessageView();
        }
    }

    void updatePinnedMessageView() {
        pinnedVisible = true;
    }
}
