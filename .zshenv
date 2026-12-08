# .zshenv runs for every zsh (scripts included): skip the uname fork on macOS
case $OSTYPE in darwin*) OS=Darwin ;; *) OS=`uname -a` ;; esac

case $OS in
  '\1#-Microsoft')
    unsetopt BG_NICE
    ;;
esac
[ -f "$HOME/.cargo/env" ] && . "$HOME/.cargo/env"

# Per-machine/overlay env drop-ins (e.g. extra PATH dirs). Plain `for`, so no match is a no-op.
for _f in "$HOME"/.config/zsh/env.d/*.zsh(N); do . "$_f"; done
unset _f
