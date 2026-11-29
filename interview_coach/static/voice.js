/* Copyright 2026 Konstantinos Geles */
/* SPDX-License-Identifier: Apache-2.0 */
"use strict";

const form = document.getElementById("voice-form");
const status = document.getElementById("status");
const question = document.getElementById("question");
const player = document.getElementById("question-audio");
const listening = document.getElementById("listening");
const done = document.getElementById("done");
const start = document.getElementById("start");
const posting = document.getElementById("posting");
const interview = document.getElementById("interview");
const wordCount = document.getElementById("word-count");
const sample = document.getElementById("sample");

function updateWords() {
    const count = posting.value.trim().split(/\s+/).filter(Boolean).length;
    wordCount.textContent = `${count} words · minimum 150`;
    start.disabled = count < 150;
}
posting.addEventListener("input", updateWords);
sample.addEventListener("click", async () => {
    try {
        const response = await fetch("/static/sample-posting.txt");
        if (!response.ok) throw new Error("Sample unavailable");
        posting.value = await response.text();
        updateWords();
        posting.focus();
    } catch (error) {
        wordCount.textContent = "Sample unavailable. Please paste a public posting.";
    }
});
updateWords();
const phases = Object.freeze(JSON.parse(form.dataset.phases));
const adapters = Object.freeze(JSON.parse(form.dataset.adapters));
let activeAdapter = adapters.SPEECH_TO_TEXT;
const silenceMs = Number(form.dataset.silence) * 1000;
const maximumMs = Number(form.dataset.maximum) * 1000;
const pcmRate = Number(form.dataset.rate);
let stream;
let context;
let sessionPath;
let stopRecording;
const requests = new AbortController();

async function _request(url, options = {}) {
    const response = await fetch(url, { ...options, signal: requests.signal });
    if (!response.ok) {
        if (sessionPath && response.status === 502) {
            window.location.assign(`${sessionPath}/report`);
        }
        if (response.status === 422 || response.status === 503) {
            const detail = await response.json();
            throw new Error(typeof detail.detail === "string" ? detail.detail : "Please check your job posting.");
        }
        throw new Error(await response.text());
    }
    return response;
}

async function _play(sequence) {
    activeAdapter = adapters.TEXT_TO_SPEECH;
    player.src = `${sessionPath}/audio?sequence=${sequence}`;
    player.hidden = false;
    status.textContent = "Press Play to hear the question. Recording starts when it finishes.";
    await new Promise((resolve, reject) => {
        player.onended = resolve;
        player.onerror = () => reject(new Error("Text to speech failed: audio playback."));
        player.onplaying = () => {
            status.textContent = "Listen to the question. Recording starts afterwards.";
        };
        player.load();
        player.play().catch(() => {
            status.textContent = "Press Play to hear the question. Recording starts when it finishes.";
        });
    });
    player.hidden = true;
}

async function _record() {
    activeAdapter = adapters.SPEECH_TO_TEXT;
    const recorder = new MediaRecorder(stream);
    const chunks = [];
    const source = context.createMediaStreamSource(stream);
    const analyser = context.createAnalyser();
    analyser.fftSize = 2048;
    source.connect(analyser);
    const samples = new Float32Array(analyser.fftSize);
    let lastSound = performance.now();
    let timer;
    let maximum;
    let finish;
    const recorded = new Promise((resolve, reject) => {
        finish = () => recorder.stop();
        recorder.ondataavailable = event => chunks.push(event.data);
        recorder.onstop = () => resolve(new Blob(chunks, { type: recorder.mimeType }));
        recorder.onerror = () => reject(new Error("Speech to text failed: recording."));
    });
    let stopped = false;
    stopRecording = () => {
        if (stopped) return;
        stopped = true;
        clearInterval(timer);
        clearTimeout(maximum);
        done.disabled = true;
        listening.hidden = true;
        finish();
    };
    done.onclick = stopRecording;
    recorder.start();
    listening.hidden = false;
    done.disabled = false;
    status.textContent = `Speak now. Done or ${silenceMs / 1000} seconds of silence ends your answer.`;
    timer = setInterval(() => {
        analyser.getFloatTimeDomainData(samples);
        let energy = 0;
        for (const sample of samples) energy += sample * sample;
        if (Math.sqrt(energy / samples.length) >= 0.01) lastSound = performance.now();
        if (performance.now() - lastSound >= silenceMs) stopRecording();
    }, 50);
    maximum = setTimeout(stopRecording, maximumMs);
    try {
        return await recorded;
    } finally {
        clearInterval(timer);
        clearTimeout(maximum);
        source.disconnect();
        analyser.disconnect();
        done.disabled = true;
        listening.hidden = true;
        done.onclick = null;
        stopRecording = undefined;
    }
}

async function _pcm(blob) {
    const decoded = await context.decodeAudioData(await blob.arrayBuffer());
    const frames = Math.min(Math.ceil(decoded.duration * pcmRate), maximumMs * pcmRate / 1000);
    const offline = new OfflineAudioContext(1, frames, pcmRate);
    const source = offline.createBufferSource();
    source.buffer = decoded;
    source.connect(offline.destination);
    source.start();
    const rendered = await offline.startRendering();
    const samples = rendered.getChannelData(0);
    const bytes = new ArrayBuffer(samples.length * 2);
    const output = new DataView(bytes);
    for (let i = 0; i < samples.length; i++) {
        const sample = Math.max(-1, Math.min(1, samples[i]));
        output.setInt16(i * 2, Math.round(sample * (sample < 0 ? 32768 : 32767)), true);
    }
    return bytes;
}

async function _session() {
    let after = 0;
    while (true) {
        const response = await _request(`${sessionPath}/event?after=${after}`);
        const event = await response.json();
        if (event.phase === phases.COMPLETE || event.phase === phases.FAILED) {
            window.location.assign(`${sessionPath}/report`);
            return;
        }
        if (event.phase !== phases.READY || event.sequence <= after) continue;
        after = event.sequence;
        question.textContent = event.question;
        await _play(after);
        const recording = await _record();
        status.textContent = "Transcribing your answer...";
        const pcm = await _pcm(recording);
        await _request(`${sessionPath}/answer?sequence=${after}`, {
            method: "POST",
            headers: { "Content-Type": "application/octet-stream" },
            body: pcm,
        });
        status.textContent = "Preparing the next question or report...";
    }
}

async function _cleanup() {
    if (stopRecording) stopRecording();
    if (stream) {
        stream.getTracks().forEach(track => track.stop());
        stream = undefined;
    }
    if (context) {
        const closing = context;
        context = undefined;
        await closing.close();
    }
}

form.addEventListener("submit", async event => {
    event.preventDefault();
    if (posting.value.trim().split(/\s+/).filter(Boolean).length < 150) {
        updateWords();
        posting.focus();
        return;
    }
    interview.hidden = false;
    start.disabled = true;
    sample.disabled = true;
    posting.readOnly = true;
    sessionPath = undefined;
    activeAdapter = adapters.SPEECH_TO_TEXT;
    try {
        context = new AudioContext();
        await context.resume();
        status.textContent = "Checking AI availability...";
        await _request("/voice/availability", { cache: "no-store" });
        stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        const response = await _request("/voice", { method: "POST", body: new FormData(form) });
        sessionPath = (await response.json()).url;
        form.hidden = true;
        status.textContent = "Preparing your questions...";
        await _session();
    } catch (error) {
        status.textContent = sessionPath ? `${activeAdapter} failed. ${error.message}` : error.message;
        if (sessionPath) {
            try {
                await fetch(`${sessionPath}/failure`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ adapter: activeAdapter }),
                    signal: requests.signal,
                });
                window.location.assign(`${sessionPath}/report`);
            } catch (failure) {
                status.textContent += ` ${failure.message}`;
            }
        }
    } finally {
        await _cleanup();
        form.hidden = false;
        posting.readOnly = false;
        sample.disabled = false;
        updateWords();
    }
});

window.addEventListener("pagehide", () => {
    requests.abort();
    _cleanup();
});
