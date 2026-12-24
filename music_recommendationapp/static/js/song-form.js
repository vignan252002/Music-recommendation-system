/* Checks a chosen song before upload, and shows that a slow upload is still working. */
(function () {
    'use strict';
    const form = document.getElementById('music-form');
    const input = form.querySelector('input[type=file]');
    const note = document.getElementById('file-check');
    const title = form.querySelector('[name=title]');
    let link;

    input.addEventListener('change', () => {
        const file = input.files[0];
        if (link) URL.revokeObjectURL(link);
        note.textContent = '';
        if (!file) return;
        if (!title.value) title.value = file.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ').trim();
        link = URL.createObjectURL(file);
        const audio = new Audio(link);
        const size = (file.size / 1048576).toFixed(1) + ' MB';
        audio.addEventListener('loadedmetadata', () => {
            const s = Math.round(audio.duration);
            note.textContent = `Ready: ${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')} long, ${size}`;
        });
        audio.addEventListener('error', () => { note.textContent = 'This file does not play in your browser. Please choose another one.'; });
    });

    form.addEventListener('submit', () => {
        if (input.files.length) document.getElementById('uploading').textContent = 'Uploading the song. Please keep this page open.';
        setTimeout(() => form.querySelectorAll('[data-save]').forEach((button) => { button.disabled = true; }));
    });
    window.addEventListener('pageshow', () => form.querySelectorAll('[data-save]').forEach((button) => { button.disabled = false; }));
})();
