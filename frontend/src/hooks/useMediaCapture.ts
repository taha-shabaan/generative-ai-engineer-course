import { useCallback, useRef, useState } from 'react';
import { transcribeVoiceAudio, uploadAttachment } from '../api/uploads';
import type { UploadResponseDto } from '../types/api';

export interface MediaUploadsApiAdapter {
  uploadAttachment: typeof uploadAttachment;
  transcribeVoiceAudio: typeof transcribeVoiceAudio;
}

export interface UseMediaCaptureOptions {
  uploadsApi?: MediaUploadsApiAdapter;
  onTranscript?: (transcript: string) => void;
}

export interface MediaCaptureState {
  geoLocation: { latitude: number; longitude: number } | null;
  setGeoLocation: React.Dispatch<
    React.SetStateAction<{ latitude: number; longitude: number } | null>
  >;
  pendingAttachments: UploadResponseDto[];
  setPendingAttachments: React.Dispatch<React.SetStateAction<UploadResponseDto[]>>;
  clearPendingAttachments: () => void;
  isUploadingImage: boolean;
  isListening: boolean;
  setIsListening: React.Dispatch<React.SetStateAction<boolean>>;
  multimodalNotice: string | null;
  imageInputRef: React.RefObject<HTMLInputElement | null>;
  handleRequestGeolocation: () => void;
  handleImageFileChange: (event: React.ChangeEvent<HTMLInputElement>) => Promise<void>;
  handleToggleListening: () => Promise<void>;
  speakAssistantReply: (content: string) => void;
}

const DEFAULT_MEDIA_UPLOADS_API: MediaUploadsApiAdapter = {
  uploadAttachment,
  transcribeVoiceAudio,
};

/**
 * Manages multimodal Attachment capture: browser geolocation, image uploads,
 * MediaRecorder voice transcription, and speechSynthesis playback.
 */
export function useMediaCapture(options: UseMediaCaptureOptions = {}): MediaCaptureState {
  const { uploadsApi = DEFAULT_MEDIA_UPLOADS_API, onTranscript } = options;

  const [geoLocation, setGeoLocation] = useState<{ latitude: number; longitude: number } | null>(
    null,
  );
  const [pendingAttachments, setPendingAttachments] = useState<UploadResponseDto[]>([]);
  const [isUploadingImage, setIsUploadingImage] = useState(false);
  const [isListening, setIsListening] = useState(false);
  const [multimodalNotice, setMultimodalNotice] = useState<string | null>(null);

  const imageInputRef = useRef<HTMLInputElement | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const mediaStreamRef = useRef<MediaStream | null>(null);

  const clearPendingAttachments = useCallback(() => {
    setPendingAttachments([]);
  }, []);

  const handleRequestGeolocation = () => {
    if (geoLocation) {
      setGeoLocation(null);
      setMultimodalNotice(null);
      return;
    }
    if (!navigator.geolocation?.getCurrentPosition) {
      setMultimodalNotice('Geolocation is not supported in this browser.');
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setGeoLocation({
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
        });
        setMultimodalNotice(null);
      },
      (err) => {
        setMultimodalNotice(err.message || 'Location permission denied.');
      },
    );
  };

  const handleImageFileChange = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) {
      return;
    }
    setIsUploadingImage(true);
    setMultimodalNotice(null);
    try {
      const uploaded = await uploadsApi.uploadAttachment(file);
      setPendingAttachments((prev) => [...prev, uploaded]);
    } catch (err) {
      setMultimodalNotice(err instanceof Error ? err.message : 'Image upload failed.');
    } finally {
      setIsUploadingImage(false);
    }
  };

  const handleToggleListening = async () => {
    if (isListening) {
      if (mediaRecorderRef.current) {
        mediaRecorderRef.current.stop();
        mediaRecorderRef.current = null;
      }
      setIsListening(false);
      return;
    }

    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setIsListening(true);
      return;
    }

    setMultimodalNotice(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaStreamRef.current = stream;
      audioChunksRef.current = [];
      const recorder = new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (event: BlobEvent) => {
        if (event.data && event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };

      recorder.onstop = () => {
        for (const track of mediaStreamRef.current?.getTracks() ?? []) {
          track.stop();
        }
        mediaStreamRef.current = null;
        const audioBlob = new Blob(audioChunksRef.current, {
          type: recorder.mimeType || 'audio/webm',
        });
        audioChunksRef.current = [];
        if (audioBlob.size === 0) {
          return;
        }
        void uploadsApi
          .transcribeVoiceAudio(audioBlob)
          .then((result) => {
            if (result.transcript) {
              onTranscript?.(result.transcript);
            }
          })
          .catch((err) => {
            setMultimodalNotice(
              err instanceof Error ? err.message : 'Voice transcription failed.',
            );
          });
      };

      recorder.start();
      setIsListening(true);
    } catch (err) {
      setIsListening(false);
      setMultimodalNotice(err instanceof Error ? err.message : 'Microphone access denied.');
    }
  };

  const speakAssistantReply = useCallback((content: string) => {
    if (
      content.trim() &&
      typeof window !== 'undefined' &&
      'speechSynthesis' in window &&
      typeof SpeechSynthesisUtterance !== 'undefined'
    ) {
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(new SpeechSynthesisUtterance(content));
    }
  }, []);

  return {
    geoLocation,
    setGeoLocation,
    pendingAttachments,
    setPendingAttachments,
    clearPendingAttachments,
    isUploadingImage,
    isListening,
    setIsListening,
    multimodalNotice,
    imageInputRef,
    handleRequestGeolocation,
    handleImageFileChange,
    handleToggleListening,
    speakAssistantReply,
  };
}
