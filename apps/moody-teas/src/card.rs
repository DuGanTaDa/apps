//! The member card: the code, the first name, the leaves, how they are kept and how the phone sends them.
//!
//! The Moody Teas app on the phone talks to this app directly. Every message starts with `MT1`:
//!
//! | From | Message | |
//! |---|---|---|
//! | watch | `?` `has_card:u8` | the app opened, or the card left |
//! | phone | `D` `code[15]` `leaves:u32` `goal:u32` `name` | the card of whoever is signed in |
//! | phone | `C` `code[15]` `leaves:u32` `name` | the same from a phone app that does not send the goal yet |
//! | phone | `X` `code[15]` | they signed out |
//! | watch | `K` | this card is here |
//! | watch | `N` | another card is here; it has to leave first |
//!
//! Numbers are little-endian; `leaves` is all ones when the phone doesn't know it. `goal` is how many leaves one free
//! drink takes, 0 when the phone doesn't know it. `name` is the rest, UTF-8.
//!
//! The phone also leaves its last `D` or `X` on the watch as the app's start message (the stub's `PUSH`), so the card
//! is current when the app opens without the phone near.

const PREFIX: &[u8] = b"042";
pub const CODE: usize = 15;
const LETTERS: &[u8] = b"0123456789ABCDEFGHJKMNPQRSTVWXYZ";
const NAME: usize = 48;

/// The longest a card is when it is written out.
pub const WRITTEN: usize = CODE + 8 + NAME;
const UNKNOWN: u32 = u32::MAX;
pub const MOST: u32 = 9_999_999;

const HERE: &[u8] = b"MT1K";
const OTHER: &[u8] = b"MT1N";
const EMPTY: &[u8] = b"MT1?\0";
const FULL: &[u8] = b"MT1?\x01";

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Name {
    buf: [u8; NAME],
    len: usize,
}

impl Name {
    pub fn new(text: &[u8]) -> Option<Name> {
        let mut buf = [0; NAME];
        buf.get_mut(..text.len())?.copy_from_slice(text);
        let good = !core::str::from_utf8(text).ok()?.chars().any(char::is_control);
        good.then_some(Name { buf, len: text.len() })
    }

    pub fn as_str(&self) -> &str {
        core::str::from_utf8(&self.buf[..self.len]).unwrap_or("")
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Card {
    pub code: [u8; CODE],
    pub leaves: Option<u32>,
    /// How many leaves one free drink takes.
    pub goal: Option<u32>,
    pub name: Name,
}

impl Card {
    /// `code[15]` `leaves:u32` `name`: what a phone app without the goal sends, and what the first version kept.
    pub fn read_without_goal(bytes: &[u8]) -> Option<Card> {
        let (code, rest) = bytes.split_first_chunk::<CODE>()?;
        let (leaves, name) = rest.split_first_chunk::<4>()?;
        let leaves = u32::from_le_bytes(*leaves);
        let good = code.starts_with(PREFIX) && code.iter().all(|b| LETTERS.contains(b));
        if !good || (leaves > MOST && leaves != UNKNOWN) {
            return None;
        }
        Some(Card { code: *code, leaves: (leaves != UNKNOWN).then_some(leaves), goal: None, name: Name::new(name)? })
    }

    /// `code[15]` `leaves:u32` `goal:u32` `name`.
    pub fn read(bytes: &[u8]) -> Option<Card> {
        let (head, rest) = bytes.split_at_checked(CODE + 4)?;
        let (goal, name) = rest.split_first_chunk::<4>()?;
        let goal = u32::from_le_bytes(*goal);
        let mut card = Card::read_without_goal(head)?;
        card.name = Name::new(name)?;
        card.goal = (1..=MOST).contains(&goal).then_some(goal);
        (goal <= MOST).then_some(card)
    }

    /// The bytes `read` takes; gives the part of `out` it filled.
    pub fn write<'a>(&self, out: &'a mut [u8; WRITTEN]) -> &'a [u8] {
        out[..CODE].copy_from_slice(&self.code);
        out[CODE..CODE + 4].copy_from_slice(&self.leaves.unwrap_or(UNKNOWN).to_le_bytes());
        out[CODE + 4..CODE + 8].copy_from_slice(&self.goal.unwrap_or(0).to_le_bytes());
        out[CODE + 8..].copy_from_slice(&self.name.buf);
        &out[..CODE + 8 + self.name.len]
    }

    /// Leaves still to earn for the next free drink.
    pub fn leaves_to_go(&self) -> Option<u32> {
        let (leaves, goal) = (self.leaves?, self.goal?);
        Some(goal - leaves % goal)
    }

    /// Free drinks the leaves already cover.
    pub fn drinks(&self) -> u32 {
        match (self.leaves, self.goal) {
            (Some(leaves), Some(goal)) => leaves / goal,
            _ => 0,
        }
    }
}

/// Said when the app opens, so a phone that listens answers right away.
pub fn hello(card: Option<&Card>) -> &'static [u8] {
    if card.is_some() { FULL } else { EMPTY }
}

/// One message from the phone: changes `card` and gives the answer to send back.
pub fn take(card: &mut Option<Card>, m: &[u8]) -> Option<&'static [u8]> {
    let (kind, body) = m.strip_prefix(b"MT1")?.split_first()?;
    match kind {
        b'C' | b'D' => {
            let mut sent = if *kind == b'D' { Card::read(body)? } else { Card::read_without_goal(body)? };
            if let Some(here) = card {
                if here.code != sent.code {
                    return Some(OTHER);
                }
                sent.leaves = sent.leaves.or(here.leaves);
                sent.goal = sent.goal.or(here.goal);
            }
            *card = Some(sent);
            Some(HERE)
        }
        b'X' => {
            let code: &[u8; CODE] = body.try_into().ok()?;
            if card.is_some_and(|here| here.code != *code) {
                return Some(OTHER);
            }
            *card = None;
            Some(EMPTY)
        }
        _ => None,
    }
}

#[cfg(test)]
pub mod tests {
    use super::*;

    pub const TEST: &[u8; CODE] = b"0420123456789AB";
    const ELSE: &[u8; CODE] = b"042BBBBBBBBBBBB";

    fn message(code: &[u8; CODE], leaves: u32, name: &str) -> Vec<u8> {
        [b"MT1C", &code[..], &leaves.to_le_bytes(), name.as_bytes()].concat()
    }

    fn with_goal(code: &[u8; CODE], leaves: u32, goal: u32, name: &str) -> Vec<u8> {
        [b"MT1D", &code[..], &leaves.to_le_bytes(), &goal.to_le_bytes(), name.as_bytes()].concat()
    }

    fn away(code: &[u8; CODE]) -> Vec<u8> {
        [b"MT1X", &code[..]].concat()
    }

    pub fn test(leaves: Option<u32>, goal: Option<u32>, name: &str) -> Card {
        Card { code: *TEST, leaves, goal, name: Name::new(name.as_bytes()).unwrap() }
    }

    #[test]
    fn follows_who_is_signed_in() {
        let mut card = None;
        assert_eq!(take(&mut card, &message(TEST, 245, "Jordan")), Some(HERE));
        assert_eq!(card, Some(test(Some(245), None, "Jordan")));
        assert_eq!(take(&mut card, &message(TEST, UNKNOWN, "José")), Some(HERE));
        assert_eq!(card, Some(test(Some(245), None, "José")), "the last count stays");
        assert_eq!(take(&mut card, &message(ELSE, 9, "")), Some(OTHER));
        assert_eq!(take(&mut card, &away(ELSE)), Some(OTHER));
        assert_eq!(card, Some(test(Some(245), None, "José")));
        assert_eq!(take(&mut card, &away(TEST)), Some(EMPTY));
        assert_eq!(card, None);
        assert_eq!(take(&mut card, &message(ELSE, 9, "")), Some(HERE));
    }

    #[test]
    fn refuses_anything_else() {
        let bad = [
            message(b"0430123456789AB", 1, ""),
            message(b"042012345678 AB", 1, ""),
            message(TEST, MOST + 1, ""),
            message(TEST, 1, "a\nb"),
            message(TEST, 1, &"a".repeat(NAME + 1)),
            [&message(TEST, 1, "")[..], &[0xFF]].concat(),
            message(TEST, 1, "")[..22].to_vec(),
            [&away(TEST)[..], b"0"].concat(),
            b"MT1L".to_vec(),
            b"R1A".to_vec(),
            vec![],
        ];
        for m in bad {
            let mut card = None;
            assert_eq!((take(&mut card, &m), card), (None, None), "{m:?}");
        }
    }

    #[test]
    fn the_goal_comes_with_the_newer_message_and_stays() {
        let mut card = None;
        assert_eq!(take(&mut card, &with_goal(TEST, 245, 100, "Jordan")), Some(HERE));
        assert_eq!(card, Some(test(Some(245), Some(100), "Jordan")));
        assert_eq!(take(&mut card, &message(TEST, 250, "Jordan")), Some(HERE));
        assert_eq!(card, Some(test(Some(250), Some(100), "Jordan")), "a phone without the goal keeps the last one");
        assert_eq!(take(&mut card, &with_goal(TEST, UNKNOWN, 0, "Jordan")), Some(HERE));
        assert_eq!(card, Some(test(Some(250), Some(100), "Jordan")));
        assert_eq!(take(&mut card, &with_goal(ELSE, 1, 100, "")), Some(OTHER));
        for bad in [with_goal(TEST, 1, MOST + 1, ""), with_goal(TEST, 1, 100, "")[..26].to_vec()] {
            assert_eq!(take(&mut None, &bad), None, "{bad:?}");
        }
    }

    #[test]
    fn leaves_still_to_go_and_drinks_ready() {
        let facts = |leaves, goal| (test(leaves, goal, "").leaves_to_go(), test(leaves, goal, "").drinks());
        assert_eq!(facts(Some(0), Some(100)), (Some(100), 0));
        assert_eq!(facts(Some(45), Some(100)), (Some(55), 0));
        assert_eq!(facts(Some(100), Some(100)), (Some(100), 1));
        assert_eq!(facts(Some(245), Some(100)), (Some(55), 2));
        assert_eq!(facts(Some(245), None), (None, 0));
        assert_eq!(facts(None, Some(100)), (None, 0));
    }

    #[test]
    fn written_and_read() {
        let mut out = [0; WRITTEN];
        for card in [test(None, None, ""), test(Some(12), Some(100), &"a".repeat(NAME))] {
            assert_eq!(Card::read(card.write(&mut out)), Some(card));
        }
    }
}
