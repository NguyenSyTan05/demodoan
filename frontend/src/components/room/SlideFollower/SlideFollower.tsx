"use client";
import React, { useEffect, useRef, useState, type ReactNode } from 'react';
import { Document, Page, pdfjs } from 'react-pdf';
import 'react-pdf/dist/Page/AnnotationLayer.css';
import 'react-pdf/dist/Page/TextLayer.css';
import { Presentation } from 'lucide-react';
import { aiFetch, aiWebSocket, aiWsUrl } from '../../../lib/ai';
import type { Stroke } from '../PenLayer';

pdfjs.GlobalWorkerOptions.workerSrc = new URL(
  'pdfjs-dist/build/pdf.worker.min.mjs',
  import.meta.url,
).toString();

interface DeckState {
  has_file: boolean;
  filename: string;
  version: number;
  page: number;
  pen?: Stroke[];
}

/** Nguồn của nét bút nhận được: 'state' (vào phòng / đổi file), 'page' (đổi trang), 'pen' (giảng viên vẽ thêm). */
export type PenSource = 'state' | 'page' | 'pen';

const RECONNECT_MS = 2000;
const RESYNC_MS = 3000;

/**
 * [CUSTOM] Khung slide của SINH VIÊN: tải file PDF mà giảng viên chia sẻ (cùng phiên) và
 * tự chuyển theo số trang giảng viên đang mở. Sinh viên chỉ xem, không điều khiển.
 *
 * Độ bền: WebSocket /api/v1/ws/slides đẩy 'state' (đổi file / mới vào) và 'page' (chuyển slide);
 * nếu kết nối rơi thì tự nối lại, và cứ RESYNC_MS giây lại đọc GET /slides/state để sửa trang
 * bị lệch (không phụ thuộc vào việc không mất tin nhắn nào).
 */
export default function SlideFollower({ onPageChange, emptyTitle, emptyDescription, zoom = 1, overlay, onPen, onScreenPen }: {
  onPageChange: (page: number, total: number) => void;
  emptyTitle: string;
  emptyDescription: string;
  /** Mức phóng to của riêng người xem (1 = vừa khung); phóng to thì khung cuộn được. */
  zoom?: number;
  /** Vẽ đè lên đúng vùng trang slide (tọa độ chuẩn hóa theo trang nên luôn khớp khi phóng to). */
  overlay?: ReactNode;
  /** Nhận nét bút của giảng viên (kèm trang và nguồn). */
  onPen?: (strokes: Stroke[], page: number, source: PenSource) => void;
  /** Nhận nét bút giảng viên vẽ trên màn hình đang chia sẻ (`share` = mã lần chia sẻ; rỗng = không có chia sẻ màn hình). */
  onScreenPen?: (share: string, strokes: Stroke[]) => void;
}) {
  const [filename, setFilename] = useState('');
  const [page, setPage] = useState(1);
  const [numPages, setNumPages] = useState(0);
  const [fileUrl, setFileUrl] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [size, setSize] = useState({ width: 0, height: 0 });
  const [pageRatio, setPageRatio] = useState(16 / 9);
  const containerRef = useRef<HTMLDivElement>(null);
  const versionRef = useRef(0);
  const urlRef = useRef<string | null>(null);
  const onPenRef = useRef(onPen);
  const onScreenPenRef = useRef(onScreenPen);
  useEffect(() => { onPenRef.current = onPen; onScreenPenRef.current = onScreenPen; });

  useEffect(() => {
    let closed = false;
    let ws: WebSocket | null = null;
    let reconnectTimer: number | undefined;
    let lastPushAt = 0; // thời điểm nhận tin đẩy gần nhất từ WebSocket

    const loadFile = async (version: number) => {
      try {
        const res = await aiFetch('/api/v1/slides/file', { cache: 'no-store' });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const blobUrl = URL.createObjectURL(await res.blob());
        if (closed) {
          URL.revokeObjectURL(blobUrl);
          return;
        }
        if (urlRef.current) URL.revokeObjectURL(urlRef.current);
        urlRef.current = blobUrl;
        versionRef.current = version;
        setNumPages(0);
        setFileUrl(blobUrl);
        setError('');
      } catch {
        if (!closed) setError('Không tải được slide của giảng viên.');
      }
    };

    const applyState = (state: DeckState) => {
      setPage(state.page);
      setFilename(state.filename);
      onPenRef.current?.(state.pen ?? [], state.page, 'state');
      if (state.has_file && state.version !== versionRef.current) void loadFile(state.version);
      else if (!state.has_file && urlRef.current) {
        // Giảng viên đóng slide cho cả phòng: bỏ slide cũ, quay về màn hình chờ.
        URL.revokeObjectURL(urlRef.current);
        urlRef.current = null;
        versionRef.current = state.version;
        setFileUrl(null);
        setNumPages(0);
      }
    };

    const connect = () => {
      if (closed) return;
      ws = aiWebSocket(aiWsUrl('/api/v1/ws/slides'));
      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          lastPushAt = Date.now();
          if (msg.type === 'state') applyState(msg as DeckState);
          else if (msg.type === 'page') {
            setPage(msg.page);
            onPenRef.current?.(Array.isArray(msg.pen) ? msg.pen : [], msg.page, 'page');
          } else if (msg.type === 'screen_pen') {
            onScreenPenRef.current?.(typeof msg.share === 'string' ? msg.share : '', Array.isArray(msg.strokes) ? msg.strokes : []);
          } else if (msg.type === 'pen') {
            onPenRef.current?.(Array.isArray(msg.strokes) ? msg.strokes : [], msg.page, 'pen');
          }
        } catch (err) {
          console.warn('Slide WebSocket parse error:', err);
        }
      };
      ws.onclose = () => {
        if (!closed) reconnectTimer = window.setTimeout(connect, RECONNECT_MS);
      };
    };
    connect();

    // Đồng bộ định kỳ: bỏ qua kết quả đọc nếu trong lúc chờ đã có tin đẩy mới hơn
    const resync = window.setInterval(async () => {
      const startedAt = Date.now();
      try {
        const res = await aiFetch('/api/v1/slides/state', { cache: 'no-store' });
        if (!res.ok || closed || lastPushAt > startedAt) return;
        applyState(await res.json());
      } catch {
        /* lượt sau thử lại */
      }
    }, RESYNC_MS);

    return () => {
      closed = true;
      window.clearTimeout(reconnectTimer);
      window.clearInterval(resync);
      ws?.close();
      if (urlRef.current) {
        URL.revokeObjectURL(urlRef.current);
        urlRef.current = null;
      }
    };
  }, []);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const observer = new ResizeObserver(([entry]) => {
      setSize({ width: entry.contentRect.width, height: entry.contentRect.height });
    });
    observer.observe(container);
    return () => observer.disconnect();
  }, []);

  const shownPage = numPages ? Math.min(page, numPages) : page;
  useEffect(() => {
    onPageChange(shownPage, numPages);
  }, [shownPage, numPages, onPageChange]);

  const fitWidth = Math.floor(Math.min(size.width, size.height * pageRatio));
  const width = Math.floor(fitWidth * zoom);
  return (
    <div ref={containerRef} className={'flex h-full min-h-0 min-w-0 text-slate-900 ' + (zoom > 1 ? 'overflow-auto' : 'overflow-hidden')} aria-label={filename || 'Slides'}>
      {!fileUrl ? <div className="m-auto px-4 text-center">
        <Presentation size={36} className="mx-auto mb-3 text-blue-600" aria-hidden />
        <h2 className="text-base font-semibold">{emptyTitle}</h2>
        <p className="mt-1 text-sm text-slate-600">{error || emptyDescription}</p>
      </div> : <Document className="m-auto" file={fileUrl} onLoadSuccess={({ numPages: total }) => setNumPages(total)}
        loading={<p>Đang tải slide…</p>} error={<p>Không hiển thị được file PDF.</p>}>
        {numPages > 0 && width > 0 && <div className="relative" style={{ width }}>
          <Page pageNumber={shownPage} width={width}
            onLoadSuccess={pdfPage => {
              const { width: pageWidth, height } = pdfPage.getViewport({ scale: 1 });
              setPageRatio(pageWidth / height);
            }} />
          {overlay}
        </div>}
      </Document>}
    </div>
  );
}
