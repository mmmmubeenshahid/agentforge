/**
 * useWebSocket — generic WebSocket hook for real-time bidirectional communication.
 *
 * Provides connection management, message buffering, and auto-reconnect.
 * Used alongside the SSE-based useRunStream for cases where bidirectional
 * communication is needed (e.g., REPL mode, multi-agent collaboration).
 */

import { useState, useEffect, useRef, useCallback } from "react";

const DEFAULT_RECONNECT_DELAY = 2000;
const MAX_RECONNECT_ATTEMPTS = 5;

export function useWebSocket(url, options = {}) {
  const {
    autoConnect = false,
    reconnect = true,
    reconnectDelay = DEFAULT_RECONNECT_DELAY,
    maxReconnectAttempts = MAX_RECONNECT_ATTEMPTS,
    onMessage: onMessageCallback,
    onOpen: onOpenCallback,
    onClose: onCloseCallback,
    onError: onErrorCallback,
    protocols,
  } = options;

  const [status, setStatus] = useState("disconnected");
  const [lastMessage, setLastMessage] = useState(null);
  const [messageHistory, setMessageHistory] = useState([]);

  const wsRef = useRef(null);
  const reconnectCountRef = useRef(0);
  const reconnectTimerRef = useRef(null);
  const urlRef = useRef(url);
  const mountedRef = useRef(true);

  useEffect(() => {
    urlRef.current = url;
  }, [url]);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      _cleanup();
    };
  }, []);

  const _cleanup = useCallback(() => {
    if (reconnectTimerRef.current) {
      clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
    if (wsRef.current) {
      wsRef.current.onopen = null;
      wsRef.current.onclose = null;
      wsRef.current.onmessage = null;
      wsRef.current.onerror = null;
      if (
        wsRef.current.readyState === WebSocket.OPEN ||
        wsRef.current.readyState === WebSocket.CONNECTING
      ) {
        wsRef.current.close();
      }
      wsRef.current = null;
    }
  }, []);

  const connect = useCallback(
    (overrideUrl) => {
      const targetUrl = overrideUrl || urlRef.current;
      if (!targetUrl) return;

      _cleanup();

      if (!mountedRef.current) return;
      setStatus("connecting");

      try {
        const ws = protocols
          ? new WebSocket(targetUrl, protocols)
          : new WebSocket(targetUrl);

        ws.onopen = (event) => {
          if (!mountedRef.current) return;
          setStatus("connected");
          reconnectCountRef.current = 0;
          onOpenCallback?.(event);
        };

        ws.onmessage = (event) => {
          if (!mountedRef.current) return;

          let parsed;
          try {
            parsed = JSON.parse(event.data);
          } catch {
            parsed = event.data;
          }

          const message = {
            data: parsed,
            raw: event.data,
            timestamp: Date.now(),
          };

          setLastMessage(message);
          setMessageHistory((prev) => [...prev.slice(-99), message]);
          onMessageCallback?.(message);
        };

        ws.onclose = (event) => {
          if (!mountedRef.current) return;
          setStatus("disconnected");
          wsRef.current = null;
          onCloseCallback?.(event);

          // Auto-reconnect
          if (
            reconnect &&
            !event.wasClean &&
            reconnectCountRef.current < maxReconnectAttempts
          ) {
            const delay =
              reconnectDelay * Math.pow(1.5, reconnectCountRef.current);
            reconnectCountRef.current += 1;
            setStatus("reconnecting");

            reconnectTimerRef.current = setTimeout(() => {
              if (mountedRef.current) {
                connect(targetUrl);
              }
            }, delay);
          }
        };

        ws.onerror = (event) => {
          if (!mountedRef.current) return;
          setStatus("error");
          onErrorCallback?.(event);
        };

        wsRef.current = ws;
      } catch (err) {
        setStatus("error");
        console.error("WebSocket connection error:", err);
      }
    },
    [
      _cleanup,
      protocols,
      reconnect,
      reconnectDelay,
      maxReconnectAttempts,
      onOpenCallback,
      onMessageCallback,
      onCloseCallback,
      onErrorCallback,
    ]
  );

  const disconnect = useCallback(() => {
    reconnectCountRef.current = MAX_RECONNECT_ATTEMPTS; // prevent reconnect
    _cleanup();
    setStatus("disconnected");
  }, [_cleanup]);

  const send = useCallback(
    (data) => {
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        const payload = typeof data === "string" ? data : JSON.stringify(data);
        wsRef.current.send(payload);
        return true;
      }
      console.warn("WebSocket not connected. Cannot send.");
      return false;
    },
    []
  );

  const clearHistory = useCallback(() => {
    setMessageHistory([]);
    setLastMessage(null);
  }, []);

  // Auto-connect on mount if enabled
  useEffect(() => {
    if (autoConnect && url) {
      connect();
    }
    return () => _cleanup();
  }, [autoConnect, url]);

  return {
    status,
    connected: status === "connected",
    lastMessage,
    messageHistory,
    connect,
    disconnect,
    send,
    clearHistory,
  };
}

/**
 * useAgentWebSocket — specialized WebSocket hook for agent interactions.
 *
 * Wraps useWebSocket with agent-specific message parsing and event handling.
 */
export function useAgentWebSocket(baseUrl = "ws://localhost:8000") {
  const [agentEvents, setAgentEvents] = useState([]);
  const [currentStep, setCurrentStep] = useState(null);

  const handleMessage = useCallback((message) => {
    const data = message.data;
    if (!data || !data.type) return;

    switch (data.type) {
      case "step":
        setCurrentStep(data.step);
        setAgentEvents((prev) => [...prev, data]);
        break;
      case "status":
        setAgentEvents((prev) => [...prev, data]);
        break;
      case "error":
        setAgentEvents((prev) => [...prev, data]);
        break;
      default:
        break;
    }
  }, []);

  const ws = useWebSocket(null, {
    onMessage: handleMessage,
    reconnect: true,
  });

  const connectToRun = useCallback(
    (runId) => {
      setAgentEvents([]);
      setCurrentStep(null);
      ws.connect(`${baseUrl}/ws/runs/${runId}`);
    },
    [baseUrl, ws.connect]
  );

  const sendTask = useCallback(
    (task) => {
      return ws.send({ type: "task", content: task });
    },
    [ws.send]
  );

  return {
    ...ws,
    agentEvents,
    currentStep,
    connectToRun,
    sendTask,
    clearEvents: () => {
      setAgentEvents([]);
      setCurrentStep(null);
    },
  };
}

export default useWebSocket;
