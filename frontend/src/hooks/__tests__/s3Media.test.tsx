import { act, render, renderHook, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { CodeArtifactsTab } from '../../components/workspace/CodeArtifactsTab';
import { RagDocsTab } from '../../components/workspace/RagDocsTab';
import { getHubTheme } from '../../styles/themes';
import { useWorkspacePanel } from '../useWorkspacePanel';

const LIGHT_THEME = getHubTheme('light');

describe('S3 presigned media rendering and workspace hooks', () => {
  it('stores s3_key, s3_uri, and presigned url on RagDoc after /api/rag/upload', async () => {
    const fetchSheetsWorkspace = vi.fn().mockResolvedValue({
      sheet_name: 'Q4_AI_Hub_Tracker',
      mode: 'sandbox' as const,
      rows: [],
    });
    const saveSheetsWorkspace = vi.fn();
    const uploadRagDocument = vi.fn().mockResolvedValue({
      id: 'rag_1',
      name: 'architecture.pdf',
      pages: 4,
      chunks: 8,
      size: '120 KB',
      status: 'ready' as const,
      active: true,
      s3Key: 'hub/rag/user1/rag_1_architecture.pdf',
      s3Uri: 's3://ai-hub-media/hub/rag/user1/rag_1_architecture.pdf',
      url: 'https://ai-hub-media.s3.amazonaws.com/hub/rag/user1/rag_1_architecture.pdf?X-Amz-Signature=abc',
    });

    const { result } = renderHook(() =>
      useWorkspacePanel({
        sheetsApi: { fetchSheetsWorkspace, saveSheetsWorkspace },
        uploadsApi: { uploadRagDocument },
      }),
    );

    const file = new File(['%PDF-1.4'], 'architecture.pdf', { type: 'application/pdf' });
    await act(async () => {
      result.current.onUploadRagPdf(file);
    });

    await waitFor(() => {
      expect(result.current.ragDocs).toHaveLength(1);
    });

    expect(result.current.ragDocs[0]).toMatchObject({
      id: 'rag_1',
      s3Key: 'hub/rag/user1/rag_1_architecture.pdf',
      s3Uri: 's3://ai-hub-media/hub/rag/user1/rag_1_architecture.pdf',
      url: 'https://ai-hub-media.s3.amazonaws.com/hub/rag/user1/rag_1_architecture.pdf?X-Amz-Signature=abc',
    });
  });

  it('renders presigned S3 link in RagDocsTab when doc.url is present', () => {
    const presignedUrl =
      'https://ai-hub-media.s3.amazonaws.com/hub/rag/spec.pdf?X-Amz-Signature=sig99';
    render(
      <RagDocsTab
        theme={LIGHT_THEME}
        docs={[
          {
            id: 'rag_99',
            name: 'spec.pdf',
            pages: 2,
            chunks: 4,
            size: '42 KB',
            status: 'ready',
            active: true,
            s3Key: 'hub/rag/spec.pdf',
            s3Uri: 's3://ai-hub-media/hub/rag/spec.pdf',
            url: presignedUrl,
          },
        ]}
        isUploading={false}
        uploadError={null}
        artifacts={[]}
        onUploadPdf={vi.fn()}
        onToggleDoc={vi.fn()}
      />,
    );

    const link = screen.getByRole('link', { name: /open pdf/i });
    expect(link).toHaveAttribute('href', presignedUrl);
  });

  it('renders presigned S3 image preview directly in CodeArtifactsTab when content is empty', () => {
    const presignedImageUrl =
      'https://ai-hub-media.s3.amazonaws.com/hub/generated/img_1.png?X-Amz-Signature=imgsig';
    render(
      <CodeArtifactsTab
        theme={LIGHT_THEME}
        artifacts={[
          {
            id: 'img_1',
            kind: 'preview',
            title: 'generated-image.html',
            content: '',
            s3Key: 'hub/generated/img_1.png',
            s3Uri: 's3://ai-hub-media/hub/generated/img_1.png',
            url: presignedImageUrl,
          },
        ]}
      />,
    );

    const img = screen.getByRole('img', { name: 'generated-image.html' });
    expect(img).toHaveAttribute('src', presignedImageUrl);
  });
});
