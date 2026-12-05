import { useRef, useState } from 'react';
import type { ChangeEvent, DragEvent } from 'react';
import { Icon } from './Icon';

function fileSize(bytes: number) {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export function FileDropzone({ id, title, hint, accept, file, onChange, kind, disabled }: {
  id: string; title: string; hint: string; accept: string; file: File | null;
  onChange: (file: File | null) => void; kind: 'code' | 'file'; disabled?: boolean;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const select = (event: ChangeEvent<HTMLInputElement>) => onChange(event.target.files?.[0] ?? null);
  const drop = (event: DragEvent) => {
    event.preventDefault(); setDragging(false);
    if (!disabled) onChange(event.dataTransfer.files?.[0] ?? null);
  };
  return <div className={`dropzone ${dragging ? 'is-dragging' : ''} ${file ? 'has-file' : ''} ${disabled ? 'is-disabled' : ''}`} onDragOver={event => { event.preventDefault(); if (!disabled) setDragging(true); }} onDragLeave={() => setDragging(false)} onDrop={drop}>
    <input ref={input} id={id} className="visually-hidden" type="file" accept={accept} onChange={select} disabled={disabled} />
    <button type="button" className="dropzone-main" onClick={() => input.current?.click()} disabled={disabled}>
      <span className="file-icon"><Icon name={file ? 'check' : kind} size={21}/></span>
      <span className="dropzone-copy"><strong>{file ? file.name : title}</strong><small>{file ? `${file.type || 'Text file'} · ${fileSize(file.size)}` : hint}</small></span>
      {!file && <span className="browse-label">Browse</span>}
    </button>
    {file && <button type="button" className="remove-file" onClick={() => { onChange(null); if (input.current) input.current.value = ''; }} aria-label={`Remove ${file.name}`}><Icon name="close" size={17}/></button>}
  </div>;
}
