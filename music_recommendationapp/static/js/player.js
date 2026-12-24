/* Plays the songs listed on the page, one after another. */
(function () {
    'use strict';
    const $ = (id) => document.getElementById(id);
    const songs = JSON.parse($('queue').textContent);
    const bar = $('player');
    const rows = document.querySelectorAll('[data-song]');
    const audio = new Audio();
    const startId = Number(bar.dataset.start);
    let current = 0;
    let saved = startId;  // the server already saved the song this page was opened for
    let moving = false;   // true while the listener drags the position slider

    const clock = (s) => Number.isFinite(s) ? Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0') : '0:00';
    const fill = (input) => input.style.setProperty('--done', (100 * input.value / (input.max || 1)) + '%');

    function load(index) {
        current = (index + songs.length) % songs.length;
        const song = songs[current];
        audio.src = song.file;
        $('now-cover').src = $('back-cover').src = song.cover;
        $('now-title').textContent = song.title;
        $('now-singer').textContent = song.singer;
        $('time').textContent = $('length').textContent = '0:00';
        $('seek').value = 0;
        fill($('seek'));
        rows.forEach((row, i) => row.classList.toggle('current', i === current));
        if ('mediaSession' in navigator) {
            navigator.mediaSession.metadata = new MediaMetadata(
                {title: song.title, artist: song.singer, artwork: [{src: new URL(song.cover, location.href).href}]});
        }
    }

    const loading = (on) => bar.classList.toggle('loading', on);

    function play() {
        loading(true);
        audio.play().catch((problem) => {
            if (problem.name === 'NotAllowedError') loading(false);
            // The browser may wait for a click before it allows sound. The Play button is ready for that.
            if (problem.name === 'NotSupportedError') failed();
        });
    }

    function playSong(index) {
        load(index);
        const now = bar.querySelector('.tm-now');
        now.classList.remove('changed');
        void now.offsetWidth;  // lets the slide-in effect start again
        now.classList.add('changed');
        play();
    }

    function failed() { loading(false); $('now-singer').textContent = 'This song could not be played.'; }

    function showState() {
        const playing = !audio.paused;
        bar.classList.toggle('playing', playing);
        document.body.classList.toggle('tm-playing', playing);
        $('toggle').setAttribute('aria-label', playing ? 'Pause' : 'Play');
        $('toggle').firstElementChild.className = playing ? 'fa fa-pause' : 'fa fa-play';
    }

    function saveListen() {
        const song = songs[current];
        if (song.id === saved || !bar.dataset.played) return;
        saved = song.id;
        const token = document.querySelector('[name=csrfmiddlewaretoken]').value;
        fetch(bar.dataset.played.replace(/0$/, song.id), {method: 'POST', headers: {'X-CSRFToken': token}}).catch(() => {});
    }

    audio.addEventListener('play', showState);
    audio.addEventListener('pause', showState);
    audio.addEventListener('playing', saveListen);
    audio.addEventListener('playing', () => loading(false));
    audio.addEventListener('pause', () => loading(false));
    audio.addEventListener('waiting', () => loading(!audio.paused));
    audio.addEventListener('error', failed);
    audio.addEventListener('ended', () => { if (current + 1 < songs.length) playSong(current + 1); });
    audio.addEventListener('loadedmetadata', () => {
        $('length').textContent = clock(audio.duration);
        $('seek').max = audio.duration;
    });
    audio.addEventListener('timeupdate', () => {
        if (moving) return;
        $('time').textContent = clock(audio.currentTime);
        $('seek').value = audio.currentTime;
        fill($('seek'));
    });

    $('seek').addEventListener('input', () => { moving = true; $('time').textContent = clock($('seek').value); fill($('seek')); });
    $('seek').addEventListener('change', () => { audio.currentTime = $('seek').value; moving = false; });
    $('volume').addEventListener('input', () => { audio.volume = $('volume').value; fill($('volume')); });
    const toggle = () => audio.paused ? play() : audio.pause();
    const previous = () => audio.currentTime > 3 ? (audio.currentTime = 0) : playSong(current - 1);
    const next = () => playSong(current + 1);
    $('toggle').addEventListener('click', toggle);
    $('previous').addEventListener('click', previous);
    $('next').addEventListener('click', next);
    $('play-all').addEventListener('click', () => playSong(0));
    rows.forEach((row, i) => row.addEventListener('click', () => i === current && audio.currentTime ? toggle() : playSong(i)));

    // Full screen: the same player grows, and the page behind it cannot be reached meanwhile.
    const behind = [...bar.parentElement.children, ...document.querySelectorAll('.header-area, .tm-footer')].filter((part) => part !== bar);
    function setFull(on) {
        const change = () => {
            bar.classList.toggle('full', on);
            document.body.classList.toggle('tm-full-open', on);
            behind.forEach((part) => { part.inert = on; });
            $('art').setAttribute('aria-expanded', on);
            $(on ? 'close-full' : 'art').focus({preventScroll: true});
        };
        const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
        if (document.startViewTransition && !still) document.startViewTransition(change); else change();
    }
    $('art').addEventListener('click', () => setFull(!bar.classList.contains('full')));
    $('close-full').addEventListener('click', () => setFull(false));
    document.addEventListener('keydown', (event) => { if (event.key === 'Escape' && bar.classList.contains('full')) setFull(false); });

    if ('mediaSession' in navigator) {
        navigator.mediaSession.setActionHandler('previoustrack', previous);
        navigator.mediaSession.setActionHandler('nexttrack', next);
    }

    fill($('volume'));
    const start = songs.findIndex((song) => song.id === startId);
    load(Math.max(start, 0));
    if (start >= 0) play();
})();
