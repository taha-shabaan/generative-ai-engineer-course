const chatForm = document.getElementById("chat-form");
const userInput = document.getElementById("user-input");
const sendBtn = document.getElementById("send-btn");
const chatMessages = document.getElementById("chat-messages");

function scrollToBottom() {
  chatMessages.scrollTop = chatMessages.scrollHeight;
}

// Append a user or AI message bubble to the chat window
function addMessage(text, sender) {
  const article = document.createElement("article");
  article.className = `message ${sender}-message`;
  const p = document.createElement("p");
  p.textContent = text;
  article.appendChild(p);
  chatMessages.appendChild(article);
  scrollToBottom();
  return article;
}

// Append an animated "Thinking..." AI bubble and return the element so it can be replaced
function addThinkingBubble() {
  const article = document.createElement("article");
  article.className = "message ai-message thinking-message";
  article.setAttribute("aria-label", "AI is thinking");

  const label = document.createElement("span");
  label.textContent = "Thinking";

  const dots = document.createElement("span");
  dots.className = "thinking-dots";
  dots.innerHTML = "<span></span><span></span><span></span>";

  article.appendChild(label);
  article.appendChild(dots);
  chatMessages.appendChild(article);
  scrollToBottom();
  return article;
}

function setLoadingState(isLoading) {
  userInput.disabled = isLoading;
  sendBtn.disabled = isLoading;
  sendBtn.textContent = isLoading ? "..." : "Send";
}

// Scroll to the latest message on initial page load
scrollToBottom();

// Send message immediately without page reload, showing a "Thinking..." bubble until reply arrives
chatForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const message = userInput.value.trim();
  if (!message) return;

  addMessage(message, "user");
  userInput.value = "";
  setLoadingState(true);

  const thinkingBubble = addThinkingBubble();

  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ message }),
    });

    const data = await response.json();
    const replyText =
      data.response || data.error || "Something went wrong. Please try again.";

    thinkingBubble.remove();
    addMessage(replyText, "ai");
  } catch (err) {
    thinkingBubble.remove();
    addMessage("Could not connect to the Flask server.", "ai");
  } finally {
    setLoadingState(false);
    userInput.focus();
  }
});
