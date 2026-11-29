# Pluggable Multimodal Vision & Image Generation Factory

We adopted a pluggable factory for vision (Agent 04) and image generation (Agent 05), configured via `VISION_PROVIDER` and `IMAGE_PROVIDER`. It defaults to Google Gemini (Gemini 1.5 Flash Vision and Imagen 3) while allowing dynamic switching to OpenAI (GPT-4o Vision, DALL-E 3) or alternative generative image APIs.

## Considered Options
- **Hardcoded Gemini Imagen & Vision**: Limits the system to Google Cloud and prevents users from using OpenAI DALL-E or custom image generation endpoints.
- **Pluggable Factory (Chosen)**: Decouples vision analysis and image synthesis behind unified interfaces, matching the pluggable LLM and vector store architectures.
