/**
 * Logistics Kanban scan audio — HTML5 WAV beeps (works even when AudioContext is blocked).
 * Duplicate scan = 5 beeps. Wrong roll = continuous siren until Yes/No.
 */
(function () {
	"use strict";

	let wrongTimer = null;
	let wrongDialogOpen = false;
	let audioUnlocked = false;
	const beepCache = {};

	function u16(n) {
		const b = new Uint8Array(2);
		b[0] = n & 255;
		b[1] = (n >> 8) & 255;
		return b;
	}
	function u32(n) {
		const b = new Uint8Array(4);
		b[0] = n & 255;
		b[1] = (n >> 8) & 255;
		b[2] = (n >> 16) & 255;
		b[3] = (n >> 24) & 255;
		return b;
	}

	/** Build a mono 16-bit WAV data URI (square beep). */
	function makeBeepDataUri(freq, durationMs, volume) {
		const key = [freq, durationMs, volume].join(":");
		if (beepCache[key]) return beepCache[key];
		const sampleRate = 22050;
		const samples = Math.max(1, Math.floor((sampleRate * durationMs) / 1000));
		const dataSize = samples * 2;
		const buf = new ArrayBuffer(44 + dataSize);
		const view = new DataView(buf);
		const writeStr = (off, s) => {
			for (let i = 0; i < s.length; i++) view.setUint8(off + i, s.charCodeAt(i));
		};
		writeStr(0, "RIFF");
		view.setUint32(4, 36 + dataSize, true);
		writeStr(8, "WAVE");
		writeStr(12, "fmt ");
		view.setUint32(16, 16, true);
		view.setUint16(20, 1, true); // PCM
		view.setUint16(22, 1, true); // mono
		view.setUint32(24, sampleRate, true);
		view.setUint32(28, sampleRate * 2, true);
		view.setUint16(32, 2, true);
		view.setUint16(34, 16, true);
		writeStr(36, "data");
		view.setUint32(40, dataSize, true);
		const amp = Math.floor(32000 * Math.min(1, Math.max(0.05, volume || 0.85)));
		for (let i = 0; i < samples; i++) {
			const t = i / sampleRate;
			// square + short fade to avoid click
			const fade =
				i < 80 ? i / 80 : i > samples - 80 ? Math.max(0, (samples - i) / 80) : 1;
			const s = Math.sin(2 * Math.PI * freq * t) >= 0 ? amp : -amp;
			view.setInt16(44 + i * 2, Math.floor(s * fade), true);
		}
		const bytes = new Uint8Array(buf);
		let binary = "";
		const chunk = 0x8000;
		for (let i = 0; i < bytes.length; i += chunk) {
			binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
		}
		const uri = "data:audio/wav;base64," + btoa(binary);
		beepCache[key] = uri;
		return uri;
	}

	function playWav(freq, durationMs, volume) {
		return new Promise((resolve) => {
			try {
				const a = new Audio(makeBeepDataUri(freq, durationMs, volume));
				a.volume = 1;
				const done = () => resolve(true);
				a.addEventListener("ended", done);
				a.addEventListener("error", done);
				const p = a.play();
				if (p && typeof p.then === "function") {
					p.then(done).catch(() => {
						// Autoplay blocked — try frappe sound as last resort
						try {
							if (window.frappe && frappe.boot) frappe.boot.mute_sounds = 0;
							if (frappe.utils && frappe.utils.play_sound) {
								frappe.utils.play_sound(freq >= 700 ? "alert" : "error");
							}
						} catch (e) {
							/* ignore */
						}
						resolve(false);
					});
				}
			} catch (e) {
				resolve(false);
			}
		});
	}

	async function playBeepSequence(count, freq, durationMs, gapMs, volume) {
		const n = Math.max(0, Math.min(8, Math.floor(Number(count) || 0)));
		if (!n) return;
		try {
			if (window.frappe && frappe.boot) frappe.boot.mute_sounds = 0;
		} catch (e) {
			/* ignore */
		}
		for (let i = 0; i < n; i++) {
			await playWav(freq, durationMs, volume);
			if (i < n - 1 && gapMs > 0) {
				await new Promise((r) => setTimeout(r, gapMs));
			}
		}
	}

	function unlockAudio() {
		try {
			if (window.frappe && frappe.boot) frappe.boot.mute_sounds = 0;
		} catch (e) {
			/* ignore */
		}
		if (audioUnlocked) {
			return Promise.resolve(true);
		}
		audioUnlocked = true;
		// Silent unlock only — real beeps play on scan events.
		return playWav(880, 20, 0.01);
	}

	function playDuplicateBeeps() {
		playBeepSequence(5, 620, 140, 100, 0.95);
	}

	function playCorrectBeep() {
		playBeepSequence(1, 1100, 100, 0, 0.7);
	}

	function playSirenBurst() {
		try {
			if (navigator.vibrate) navigator.vibrate([200, 80, 200, 80, 300]);
		} catch (e) {
			/* ignore */
		}
		// Alternating high/low sequence
		(async () => {
			for (let i = 0; i < 6; i++) {
				await playWav(i % 2 === 0 ? 980 : 360, 160, 1);
				await new Promise((r) => setTimeout(r, 40));
			}
		})();
	}

	function stopWrongBeep() {
		if (wrongTimer) {
			clearInterval(wrongTimer);
			wrongTimer = null;
		}
		try {
			if (navigator.vibrate) navigator.vibrate(0);
		} catch (e) {
			/* ignore */
		}
	}

	function startWrongBeep() {
		stopWrongBeep();
		playSirenBurst();
		wrongTimer = setInterval(playSirenBurst, 1400);
	}

	function showWrongRollDialog(barcode, detailMessage) {
		if (wrongDialogOpen) {
			startWrongBeep();
			return;
		}
		wrongDialogOpen = true;
		startWrongBeep();
		const esc = (v) =>
			frappe.utils && frappe.utils.escape_html
				? frappe.utils.escape_html(v == null ? "" : String(v))
				: String(v == null ? "" : v);
		const d = new frappe.ui.Dialog({
			title: __("Wrong Roll"),
			fields: [{ fieldtype: "HTML", fieldname: "wrong_roll_html" }],
			primary_action_label: __("Yes"),
			primary_action() {
				d.hide();
			},
			secondary_action_label: __("No"),
			secondary_action() {
				d.hide();
			},
		});
		d.$body.html(
			'<div style="text-align:center;padding:14px 10px;">' +
				'<div style="font-size:40px;line-height:1;">⛔</div>' +
				'<div style="font-size:20px;font-weight:800;color:#b91c1c;margin:10px 0 6px;">' +
				esc(__("The roll you have scanned is wrong")) +
				"</div>" +
				(barcode ? '<div style="font-size:15px;font-weight:700;">' + esc(barcode) + "</div>" : "") +
				(detailMessage
					? '<div style="font-size:13px;color:#64748b;margin-top:10px;line-height:1.35;">' +
					  esc(detailMessage) +
					  "</div>"
					: "") +
				"</div>"
		);
		d.on_hide = () => {
			stopWrongBeep();
			wrongDialogOpen = false;
		};
		d.show();
	}

	window.lkScanAudio = {
		unlock: unlockAudio,
		playDuplicate: playDuplicateBeeps,
		playCorrect: playCorrectBeep,
		startWrong: startWrongBeep,
		stopWrong: stopWrongBeep,
		showWrongDialog: showWrongRollDialog,
		isWrongOpen: function () {
			return !!wrongDialogOpen;
		},
	};

	["pointerdown", "keydown", "touchstart", "click"].forEach((ev) => {
		document.addEventListener(
			ev,
			function () {
				unlockAudio();
			},
			{ capture: true, passive: true }
		);
	});

	function hookTransferScanAudio() {
		if (!window.frappe || typeof frappe.call !== "function" || frappe.call.__lk_scan_audio_hooked) {
			return;
		}
		const orig = frappe.call.bind(frappe);
		function wrapped(opts) {
			// Preserve both call shapes:
			//   frappe.call({ method, args })
			//   frappe.call(method, args, callback)  ← Notifications set_seen_value uses this
			let method = "";
			let callArgs = null;
			if (typeof arguments[0] === "string") {
				method = String(arguments[0] || "");
				callArgs = arguments[1] || null;
			} else if (opts && typeof opts === "object") {
				method = opts.method ? String(opts.method) : "";
				callArgs = opts.args || null;
			}
			const isTransferScan = method.indexOf("record_transfer_barcode_scan") >= 0;
			const ret = orig.apply(null, arguments);
			if (!isTransferScan || !ret || typeof ret.then !== "function") {
				return ret;
			}
			return ret.then(function (r) {
				try {
					const msg = (r && r.message) || {};
					const rawConfirm = callArgs && callArgs.confirm_unscan;
					const confirmUnscan = rawConfirm === true || rawConfirm === 1 || rawConfirm === "1";
					unlockAudio();
					if (msg.ask_unscan && !confirmUnscan) {
						playDuplicateBeeps();
					} else if (msg.ok === false && !msg.need_loading && !msg.ask_unscan) {
						const _mp = frappe.msgprint;
						frappe.msgprint = function () {};
						setTimeout(function () {
							frappe.msgprint = _mp;
						}, 1000);
						showWrongRollDialog(
							msg.batch_no || (callArgs && callArgs.barcode) || "",
							msg.error || msg.message || __("Batch not in approved transfer list.")
						);
					}
				} catch (e) {
					console.warn("lkScanAudio hook", e);
				}
				return r;
			});
		}
		wrapped.__lk_scan_audio_hooked = true;
		frappe.call = wrapped;
	}

	function boot() {
		hookTransferScanAudio();
		const old = document.getElementById("lk-scan-audio-test");
		if (old && old.parentNode) old.parentNode.removeChild(old);
	}

	if (window.frappe && frappe.ready) {
		frappe.ready(boot);
	} else {
		document.addEventListener("DOMContentLoaded", boot);
		setTimeout(boot, 500);
		setTimeout(boot, 2000);
	}
})();
