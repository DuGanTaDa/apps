//! The card left of the watch face: leaves, how many to go for a free drink, and a drink that is ready.
//!
//! The phone writes the same record while this app is closed (the stub's `PUSH`), so the bytes here are a contract:
//! `columns` and `text` below, checked by the tests against the record the phone app's own tests hold.

use crate::card::Card;
use crate::line::Line;

/// Indexes into `widget-icons/`, in file name order.
const LEAF: u8 = 0;
const CUP: u8 = 1;

pub const TITLE: &str = "Moody Teas";

pub struct Column {
    pub caption: &'static str,
    pub icon: u8,
    pub value: Line,
}

pub struct Tile {
    /// Leaves, to go, ready: as many as are known. None: there is only the text.
    pub columns: [Option<Column>; 3],
    /// The value under `TITLE` on a watch that draws text cards only, and when no column is known.
    pub text: Line,
}

impl Tile {
    pub fn new(card: Option<&Card>) -> Tile {
        let Some(card) = card else {
            return Tile { columns: [None, None, None], text: Line::new().text("Sign in on your phone") };
        };
        let Some(leaves) = card.leaves else {
            return Tile { columns: [None, None, None], text: Line::new().text("Member card") };
        };
        let count = Line::new().number(leaves).text(if leaves == 1 { " leaf" } else { " leaves" });
        let text = match card.leaves_to_go() {
            Some(to_go) => count.text("\n").number(to_go).text(" to a free drink"),
            None => count,
        };
        let drinks = card.drinks();
        let ready = Line::new().number(drinks).text(if drinks == 1 { " drink" } else { " drinks" });
        Tile {
            columns: [
                Some(Column { caption: "Leaves", icon: LEAF, value: Line::new().number(leaves) }),
                card.leaves_to_go().map(|to_go| Column { caption: "To go", icon: CUP, value: Line::new().number(to_go) }),
                (drinks > 0).then_some(Column { caption: "Ready", icon: CUP, value: ready }),
            ],
            text,
        }
    }

    pub fn columns(&self) -> impl Iterator<Item = &Column> {
        self.columns.iter().flatten()
    }

    /// Changes when what the card says changes; never 0.
    pub fn mark(&self) -> u32 {
        let mut mark: u32 = 0x811C_9DC5;
        let mut take = |bytes: &[u8]| {
            for &byte in bytes {
                mark = (mark ^ u32::from(byte)).wrapping_mul(0x0100_0193);
            }
        };
        for column in self.columns() {
            take(column.caption.as_bytes());
            take(column.value.as_str().as_bytes());
            take(&[0]);
        }
        take(self.text.as_str().as_bytes());
        mark | 1
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::card::tests::test;
    use cmf_wp2_app::{columns_record, widget_record};

    fn record(card: Option<&Card>) -> Vec<u8> {
        let tile = Tile::new(card);
        let columns: Vec<cmf_wp2_app::Column> =
            tile.columns().map(|column| cmf_wp2_app::Column { caption: column.caption, icon: Some(column.icon), value: column.value.as_str() }).collect();
        match columns_record(&columns) {
            Some((bytes, length)) => bytes[..length].to_vec(),
            None => widget_record(TITLE, tile.text.as_str())[4..].to_vec(),
        }
    }

    fn hex(bytes: &[u8]) -> String {
        bytes.iter().map(|byte| format!("{byte:02x}")).collect()
    }

    /// The same vectors are in the phone app's tests (CMFWatchTileTests): change both or neither.
    #[test]
    fn the_records_the_phone_also_writes() {
        let record_of = |leaves, goal| hex(&record(Some(&test(leaves, goal, "Jordan"))));
        assert_eq!(record_of(Some(45), Some(100)), "ff01024c6561766573000000000034350000000000000000546f20676f00000000000135350000000000000000");
        assert_eq!(
            record_of(Some(245), Some(100)),
            "ff01034c6561766573000000000032343500000000000000546f20676f00000000\
             000135350000000000000000526561647900000000000132206472696e6b730000"
        );
        assert_eq!(record_of(Some(7), None), "ff01014c6561766573000000000037000000000000000000");
        let nobody = record(None);
        assert_eq!(nobody.len(), 64);
        assert_eq!(&nobody[..10], b"Moody Teas");
        assert_eq!(&nobody[24..45], b"Sign in on your phone");
    }

    #[test]
    fn the_text_for_a_watch_without_columns() {
        let text = |leaves, goal| Tile::new(Some(&test(leaves, goal, ""))).text.as_str().to_owned();
        assert_eq!(text(Some(245), Some(100)), "245 leaves\n55 to a free drink");
        assert_eq!(text(Some(1), None), "1 leaf");
        assert_eq!(text(None, Some(100)), "Member card");
        assert!(text(Some(9_999_999), Some(9_999_999)).len() <= 39, "fits the text card's value");
    }

    #[test]
    fn the_mark_follows_what_the_card_says() {
        let mark = |leaves, goal| Tile::new(Some(&test(leaves, goal, "Jordan"))).mark();
        assert_ne!(mark(Some(245), Some(100)), mark(Some(246), Some(100)));
        assert_ne!(mark(Some(245), Some(100)), mark(Some(245), None));
        assert_eq!(mark(Some(245), Some(100)), Tile::new(Some(&test(Some(245), Some(100), "Sam"))).mark());
        assert_ne!(Tile::new(None).mark(), 0);
    }
}
